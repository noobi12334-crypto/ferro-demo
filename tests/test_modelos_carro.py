import json

import pytest

from app import db, modelos_carro, patio
from app.main import Aplicacion
from app.nucleo import VISTAS, ReglaError, ejecutar

CLAVE = "Prueba-Segura-1"
db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}
PATIO = {"nombre": "patio", "rol": "jefe_patio"}

@pytest.fixture
def app(tmp_path):
    return Aplicacion(tmp_path / "t.db", CLAVE)

@pytest.fixture
def con(app):
    c = db.conectar(app.ruta_db)
    yield c
    c.close()

def modelo(con, cod):
    return con.execute("SELECT * FROM modelo_carro WHERE codigo=?", (cod,)).fetchone()

def via(con):
    return con.execute("SELECT id FROM via WHERE codigo='P1' LIMIT 1").fetchone()[0]

def test_modelos_de_referencia_y_guias(con):
    assert {m["codigo"] for m in con.execute("SELECT codigo FROM modelo_carro")} == {m[0] for m in modelos_carro.MODELOS}
    t = modelo(con, "TAN-117")
    assert t["longitud_m"] == 18.14 and t["tara_kg"] == 41410 and t["capacidad_kg"] == 88300 and "placa" in t["nota"]
    assert modelo(con, "FUR-50")["capacidad_kg"] == 71300 and modelo(con, "TOL-GRA")["longitud_m"] == 17.7
    assert set(modelos_carro.GUIAS) == set(modelos_carro.TIPOS)
    assert all(g["que_es"] and g["inspeccion"] for g in modelos_carro.GUIAS.values())
    modelos_carro.sembrar(con)                                       # no duplica ni reimpone si se vuelve a llamar
    con.execute("DELETE FROM modelo_carro WHERE codigo='FUR-50'")
    modelos_carro.sembrar(con)
    assert modelo(con, "FUR-50") is None and con.execute("SELECT COUNT(*) FROM modelo_carro").fetchone()[0] == len(modelos_carro.MODELOS) - 1

def test_alta_con_modelo_llena_solo_lo_vacio(con):
    m = modelo(con, "FUR-60")["id"]
    r = ejecutar(con, ADMIN, "patio.alta_carro", {"inicial": "tmx", "numero": "5001", "modelo_id": m, "via_id": via(con), "tara_kg": 35000})
    assert "tipo, longitud, capacidad" in r["mensaje"] and "placa" in r["mensaje"]
    c = con.execute("SELECT * FROM carro WHERE inicial='TMX' AND numero='5001'").fetchone()
    assert (c["tipo"], c["longitud_m"], c["tara_kg"], c["capacidad_kg"], c["modelo_id"]) == ("furgon", 20.8, 35000, 93700, m)
    doc = patio.detalle_carro(con, c["id"])["carro"]["documentacion"]
    assert doc["modelo"]["codigo"] == "FUR-60" and doc["guia"]["que_es"].startswith("Carro cerrado")

def test_alta_sin_modelo_y_errores(con):
    v = via(con)
    with pytest.raises(ReglaError, match="Elige un modelo"):
        ejecutar(con, ADMIN, "patio.alta_carro", {"inicial": "TMX", "numero": "1", "via_id": v})
    ejecutar(con, ADMIN, "patio.alta_carro", {"inicial": "TMX", "numero": "2", "tipo": "gondola", "longitud_m": 16, "via_id": v})
    assert patio.detalle_carro(con, "TMX2")["carro"]["documentacion"]["modelo"] is None   # sin modelo: guía del tipo
    with pytest.raises(ReglaError, match="no trae longitud"):
        ejecutar(con, ADMIN, "patio.alta_carro", {"inicial": "TMX", "numero": "3", "modelo_id": modelo(con, "PLA-ART3")["id"], "via_id": v})
    with pytest.raises(ReglaError, match="no coincide"):
        ejecutar(con, ADMIN, "patio.alta_carro", {"inicial": "TMX", "numero": "4", "modelo_id": modelo(con, "FUR-60")["id"], "tipo": "tolva", "via_id": v})

def test_alta_de_modelos_editar_y_quitar(con):
    ejecutar(con, ADMIN, "patio.modelo_nuevo", {"codigo": "fur-x", "tipo": "furgon", "nombre": "Furgón X", "longitud_m": 18,
                                               "tara_kg": 30000, "capacidad_kg": 90000, "fuente": "placa"})
    m = modelo(con, "FUR-X")
    with pytest.raises(ReglaError, match="Ya existe"):
        ejecutar(con, ADMIN, "patio.modelo_nuevo", {"codigo": "FUR-X", "tipo": "furgon", "nombre": "otro", "fuente": "x"})
    with pytest.raises(ReglaError, match="kilogramos"):
        ejecutar(con, ADMIN, "patio.modelo_nuevo", {"codigo": "FUR-Y", "tipo": "furgon", "nombre": "Y", "tara_kg": 30, "fuente": "x"})
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, PATIO, "patio.modelo_nuevo", {"codigo": "FUR-Z", "tipo": "furgon", "nombre": "Z", "fuente": "x"})
    ejecutar(con, ADMIN, "patio.modelo_editar", {"id": m["id"], "codigo": "FUR-X", "tipo": "furgon", "nombre": "Furgón X2", "longitud_m": 19, "fuente": "placa"})
    assert modelo(con, "FUR-X")["nombre"] == "Furgón X2"
    ejecutar(con, ADMIN, "patio.alta_carro", {"inicial": "TMX", "numero": "9", "modelo_id": m["id"], "via_id": via(con)})
    r = ejecutar(con, ADMIN, "patio.modelo_quitar", {"id": m["id"]})
    assert "retirado" in r["mensaje"] and modelo(con, "FUR-X")["activo"] == 0                # lo usa un carro: no se borra
    with pytest.raises(ReglaError, match="retirado"):
        ejecutar(con, ADMIN, "patio.alta_carro", {"inicial": "TMX", "numero": "10", "modelo_id": m["id"], "via_id": via(con)})
    otro = modelo(con, "GON-REF-2")["id"]
    assert "borrado" in ejecutar(con, ADMIN, "patio.modelo_quitar", {"id": otro})["mensaje"]
    filas = VISTAS["patio.modelos"]["fn"](con, {"tipo": "furgon"})["filas"]
    assert {f["Código"] for f in filas} >= {"FUR-50", "FUR-60", "FUR-X"} and all(f["Tipo"] == "Furgón" for f in filas)

def test_ruta_modelos(app):
    assert app.atender("GET", "/api/modelos_carro", {}, None).estado == 401
    app.sesiones["t"] = {"nombre": "consulta", "expira": 9e12}
    d = json.loads(app.atender("GET", "/api/modelos_carro", {"Cookie": "sesion=t"}, None).cuerpo)
    assert len(d["modelos"]) == len(modelos_carro.MODELOS) and "tanque" in d["guias"] and "placa" in d["referencia"]
