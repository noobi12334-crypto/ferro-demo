import json
from datetime import datetime, timedelta

import pytest

from app import db, equipo, recorrido
from app.main import Aplicacion
from app.nucleo import VISTAS, ReglaError, ejecutar

CLAVE = "Prueba-Segura-1"
db.ITERACIONES = 1000
PATIO = {"nombre": "patio", "rol": "jefe_patio"}
CONSULTA = {"nombre": "consulta", "rol": "consulta"}

@pytest.fixture
def app(tmp_path):
    return Aplicacion(tmp_path / "t.db", CLAVE)

@pytest.fixture
def con(app):
    c = db.conectar(app.ruta_db)
    yield c
    c.close()

def est(con, cod):
    return con.execute("SELECT id FROM estacion WHERE codigo=?", (cod,)).fetchone()[0]

def tren(con, ident="T-1"):
    from app.patio import patio_grafico
    aptos = [c["id"] for v in patio_grafico(con, est(con, "POX"))["vias"] for c in v["carros"] if not c["no_sale"]][:3]
    return ejecutar(con, PATIO, "trenes.armar", {"identificacion": ident, "ferrocarril": "SOCD", "carros": json.dumps(aptos)})["tren"], aptos

def test_datos_de_carros_cuadran_con_el_inventario(con):
    d = equipo.datos(con)
    inv = dict(VISTAS["patio.inventario"]["fn"](con, {})["resumen"])
    assert len(d["carros"]) == inv["Carros"] and sum(c["le"] == "Cargado" for c in d["carros"]) == inv["Cargados"]
    assert sum(c["estado"] == "Mal orden" for c in d["carros"]) == inv["Mal orden"]
    claves = {k["id"] for k in d["columnas"]}
    assert all(set(c) >= claves for c in d["carros"])                  # cada columna ofrecida existe en cada carro
    c = next(x for x in d["carros"] if x["le"] == "Cargado" and x["guia"])
    assert c["bruto_t"] == round(c["tara_t"] + c["carga_t"], 1) and c["mercancia"]
    pox = est(con, "POX")
    assert {c["estacion"] for c in equipo.datos(con, pox)["carros"]} == {"POX"}

def test_carros_en_tren_y_por_ids(con):
    t, ids = tren(con)
    por_id = equipo.carros(con, ids=ids)
    assert {c["id"] for c in por_id} == set(ids) and all(c["tren"] == "T-1" and c["estado"] == "En tren" for c in por_id)
    assert equipo.carros(con, ids=[]) == []

def test_itinerario_calcula_horas_con_la_distancia(con):
    t, _ = tren(con)
    km = recorrido.distancia(con, est(con, "POX"), est(con, "CUN"))
    r = ejecutar(con, PATIO, "trenes.itinerario", {"id": t, "paradas": "pox, CUN", "salida": "2026-03-10T08:00", "velocidad": 50, "espera": 30})
    assert "2 estaciones" in r["mensaje"] and "Falta" not in r["mensaje"]
    p = con.execute("SELECT * FROM tren_parada WHERE tren_id=? ORDER BY orden", (t,)).fetchall()
    llegada = datetime(2026, 3, 10, 8, 0) + timedelta(hours=km / 50)
    assert p[0]["salida_prog"] == "2026-03-10 08:00" and p[1]["llegada_prog"] == llegada.strftime("%Y-%m-%d %H:%M") and p[1]["salida_prog"] is None
    assert con.execute("SELECT eta FROM tren WHERE id=?", (t,)).fetchone()[0] == p[1]["llegada_prog"]

def test_itinerario_sin_distancia_lo_dice_y_valida(con):
    t, _ = tren(con)
    con.execute("DELETE FROM distancia")
    r = ejecutar(con, PATIO, "trenes.itinerario", {"id": t, "paradas": "POX,CUN", "salida": "2026-03-10T08:00"})
    assert "Falta la distancia POX–CUN" in r["mensaje"]
    assert con.execute("SELECT llegada_prog FROM tren_parada WHERE tren_id=? AND orden=2", (t,)).fetchone()[0] is None
    for malo, texto in (({"paradas": "POX"}, "origen y el destino"), ({"paradas": "POX, XXX"}, "No existe"),
                        ({"paradas": "POX, POX"}, "repetidas"), ({"paradas": "POX, CUN", "velocidad": 500}, "velocidad")):
        with pytest.raises(ReglaError, match=texto):
            ejecutar(con, PATIO, "trenes.itinerario", {"id": t, "salida": "2026-03-10T08:00", "paradas": "POX, CUN", **malo})
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, CONSULTA, "trenes.itinerario", {"id": t, "paradas": "POX, CUN", "salida": "2026-03-10T08:00"})

def test_pasos_reales_y_atraso(con):
    t, _ = tren(con)
    ejecutar(con, PATIO, "trenes.itinerario", {"id": t, "paradas": "POX, CUN", "salida": "2026-03-10T08:00", "velocidad": 40})
    with pytest.raises(ReglaError, match="solo se registra la salida"):
        ejecutar(con, PATIO, "trenes.paso", {"id": t, "estacion": "POX", "evento": "llegada", "fecha": "2026-03-10T08:00"})
    with pytest.raises(ReglaError, match="no está en el recorrido"):
        ejecutar(con, PATIO, "trenes.paso", {"id": t, "estacion": "PAL", "evento": "llegada"})
    with pytest.raises(ReglaError, match="futura"):
        ejecutar(con, PATIO, "trenes.paso", {"id": t, "estacion": "POX", "evento": "salida", "fecha": "2099-01-01T00:00"})
    ejecutar(con, PATIO, "trenes.paso", {"id": t, "estacion": "POX", "evento": "salida", "fecha": "2026-03-10T08:25"})
    with pytest.raises(ReglaError, match="anterior"):
        ejecutar(con, PATIO, "trenes.paso", {"id": t, "estacion": "CUN", "evento": "llegada", "fecha": "2026-03-10T08:10"})
    x = next(r for r in recorrido.recorridos(con)["trenes"] if r["id"] == t)
    assert x["situacion"]["actual"] == "POX" and x["situacion"]["atraso_min"] == 25 and x["situacion"]["siguiente"] == "CUN"
    assert x["situacion"]["sin_registro_min"] > 0                       # la llegada programada ya pasó sin registro
    ejecutar(con, PATIO, "trenes.paso", {"id": t, "estacion": "CUN", "evento": "llegada", "fecha": "2026-03-10T20:00"})
    s = next(r for r in recorrido.recorridos(con)["trenes"] if r["id"] == t)["situacion"]
    assert s["terminado"] and s["actual"] == "CUN" and s["sin_registro_min"] is None
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, CONSULTA, "trenes.paso", {"id": t, "estacion": "CUN", "evento": "llegada"})

def test_rutas_http(app):
    assert app.atender("GET", "/api/carros", {}, None).estado == 401
    assert app.atender("GET", "/api/recorrido", {}, None).estado == 401
    app.sesiones["t"] = {"nombre": "consulta", "expira": 9e12}
    h = {"Cookie": "sesion=t"}
    d = json.loads(app.atender("GET", "/api/carros", h, None).cuerpo)
    assert d["carros"] and d["columnas"]
    assert json.loads(app.atender("GET", "/api/carros?ids=1,2", h, None).cuerpo)["carros"][0]["id"] in (1, 2)
    assert app.atender("GET", "/api/carros?ids=1,x", h, None).estado == 400
    assert app.atender("GET", "/api/carros?estacion=uno", h, None).estado == 400
    assert app.atender("GET", "/api/recorrido?estado=todos&orden=eta", h, None).estado == 200
    assert app.atender("GET", "/api/recorrido?orden=1;DROP", h, None).estado == 400
