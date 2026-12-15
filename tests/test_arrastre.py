import json

import pytest

from app import db
from app.main import Aplicacion       # noqa: F401  registra todas las vistas y acciones
from app.nucleo import ReglaError, ejecutar, filas
from app.patio import patio_grafico

db.ITERACIONES = 1000
JEFE = {"nombre": "jefe", "rol": "jefe_patio"}
MESA = {"nombre": "mesa", "rol": "mesa_carros"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def carro(con, numero):
    return con.execute("SELECT * FROM carro WHERE numero=?", (numero,)).fetchone()

def otra_via(con, c):
    """Una vía de la misma estación con lugar para el carro."""
    for v in filas(con, "SELECT * FROM via WHERE estacion_id=(SELECT estacion_id FROM via WHERE id=?) AND id<>?", c["via_id"], c["via_id"]):
        usado = con.execute("SELECT COALESCE(SUM(longitud_m),0) FROM carro WHERE via_id=? AND en_linea=1", (v["id"],)).fetchone()[0]
        if v["longitud_m"] - usado >= c["longitud_m"] and v["tipo"] != "cliente":
            return v
    raise AssertionError("no hay vía con lugar")

def ferro(con):
    return con.execute("SELECT scac FROM ferrocarril ORDER BY scac").fetchone()["scac"]

def test_mover_ahora_cambia_inventario_y_queda_confirmado(con):
    c = carro(con, "1001"); v = otra_via(con, c)
    r = ejecutar(con, JEFE, "patio.mover_ahora", {"carro_id": c["id"], "destino_id": v["id"]})
    assert "confirmado" in r["mensaje"]
    assert carro(con, "1001")["via_id"] == v["id"]
    m = con.execute("SELECT * FROM movimiento WHERE carro_id=? ORDER BY id DESC", (c["id"],)).fetchone()
    assert m["estado"] == "confirmado" and m["confirmado_por"] == "jefe"

def test_mover_ahora_requiere_permiso_de_confirmar(con):
    c = carro(con, "1001"); v = otra_via(con, c)
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, MESA, "patio.mover_ahora", {"carro_id": c["id"], "destino_id": v["id"]})
    assert carro(con, "1001")["via_id"] == c["via_id"]

def test_armar_respeta_el_orden(con):
    d = patio_grafico(con)
    aptos = [c["id"] for v in d["vias"] for c in v["carros"] if not c["no_sale"]][:3]
    orden = list(reversed(aptos))
    r = ejecutar(con, MESA, "trenes.armar", {"identificacion": "PRUEBA-1", "ferrocarril": ferro(con), "carros": json.dumps(orden)})
    tren = r["tren"]
    sec = [(x["inicial"], x["numero"]) for x in filas(con, "SELECT * FROM tren_carro WHERE tren_id=? ORDER BY secuencia", tren)]
    esperado = [(con.execute("SELECT inicial FROM carro WHERE id=?", (i,)).fetchone()[0],
                 con.execute("SELECT numero FROM carro WHERE id=?", (i,)).fetchone()[0]) for i in orden]
    assert sec == esperado
    # ya están en un tren en formación: no se pueden volver a armar
    with pytest.raises(ReglaError, match="otro tren"):
        ejecutar(con, MESA, "trenes.armar", {"identificacion": "PRUEBA-2", "ferrocarril": ferro(con), "carros": json.dumps(orden[:1])})

def test_armar_rechaza_mal_orden_y_listas_raras(con):
    c = carro(con, "1001")
    con.execute("UPDATE carro SET mal_orden=1 WHERE id=?", (c["id"],))
    with pytest.raises(ReglaError, match="Mal orden"):
        ejecutar(con, MESA, "trenes.armar", {"identificacion": "X", "ferrocarril": ferro(con), "carros": json.dumps([c["id"]])})
    for mala, error in [("[]", "al menos"), (json.dumps([c["id"], c["id"]]), "repetidos"), ("{roto", "dañada"), ('["a"]', "dañada")]:
        with pytest.raises(ReglaError, match=error):
            ejecutar(con, MESA, "trenes.armar", {"identificacion": "X", "ferrocarril": ferro(con), "carros": mala})

def test_armar_no_mezcla_estaciones(con):
    d1 = [c for v in patio_grafico(con)["vias"] for c in v["carros"] if not c["no_sale"]]
    otras = [e["id"] for e in patio_grafico(con)["estaciones"]][1:]
    d2 = [c for e in otras for v in patio_grafico(con, e)["vias"] for c in v["carros"] if not c["no_sale"]]
    if not d2:
        pytest.skip("la demo solo tiene carros en una estación")
    with pytest.raises(ReglaError, match="misma estación"):
        ejecutar(con, MESA, "trenes.armar", {"identificacion": "X", "ferrocarril": ferro(con), "carros": json.dumps([d1[0]["id"], d2[0]["id"]])})
