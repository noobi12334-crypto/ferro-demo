import pytest

from app import db
from app.main import crear_servidor     # noqa: F401  registra todas las vistas y acciones
from app.nucleo import VISTAS, ReglaError, ejecutar
from app.toneladas import Distancias

db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def est(con, codigo):
    return con.execute("SELECT id FROM estacion WHERE codigo=?", (codigo,)).fetchone()["id"]

def ver(con, **f):
    return VISTAS["reportes.toneladas_km"]["fn"](con, f)

def test_distancia_directa_y_por_ruta(con):
    d = Distancias(con)
    assert d.km(est(con, "POX"), est(con, "PRG")) == 48.7 == d.km(est(con, "PRG"), est(con, "POX"))
    assert d.km(est(con, "PRG"), est(con, "CUN")) == 378.7                     # 48.7 + 330
    assert d.km(est(con, "PAL"), est(con, "CUN")) == 890.0                     # 560+330 = 515+375
    assert d.km(est(con, "POX"), est(con, "POX")) == 0

def test_reporte_por_cliente_y_por_guia(con):
    g = con.execute("""SELECT g.* FROM guia g WHERE cargado=1 AND estado NOT IN ('borrador','anulada')""").fetchall()
    km = Distancias(con)
    esperado = sum((x["peso_kg"] or 0) / 1000 * km.km(x["origen_id"], x["destino_id"]) for x in g)
    r = ver(con)
    assert sum(f["Toneladas-km"] for f in r["filas"]) == pytest.approx(esperado, abs=len(r["filas"]))
    assert ("Sin distancia capturada", 0) in r["resumen"]
    detalle = ver(con, agrupar="guia")["filas"]
    assert len(detalle) == len(g) and all(f["Km"] == 330 for f in detalle if f["Ruta"] == "POX → CUN")

def test_guia_sin_distancia_se_cuenta_aparte(con):
    con.execute("DELETE FROM distancia")
    r = ver(con, agrupar="ruta")
    assert dict(r["resumen"])["Sin distancia capturada"] > 0 and all(f["Toneladas-km"] == 0 for f in r["filas"])

def test_catalogo_de_distancias_valida(con):
    with pytest.raises(ReglaError, match="distintas"):
        ejecutar(con, ADMIN, "catalogos.nuevo_distancia", {"origen_id": est(con, "POX"), "destino_id": est(con, "POX"), "km": 5})
    with pytest.raises(ReglaError, match="sentido contrario"):
        ejecutar(con, ADMIN, "catalogos.nuevo_distancia", {"origen_id": est(con, "PRG"), "destino_id": est(con, "POX"), "km": 50})
    r = ejecutar(con, ADMIN, "catalogos.distancia__tren_maya", {})
    assert "0 distancias" in r["mensaje"]
    con.execute("DELETE FROM distancia")
    assert "5 distancias" in ejecutar(con, ADMIN, "catalogos.distancia__tren_maya", {})["mensaje"]
