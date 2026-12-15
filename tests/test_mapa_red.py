import pytest

from app import db, red
from app.main import crear_servidor     # noqa: F401  registra todas las vistas y acciones
from app.nucleo import VISTAS

db.ITERACIONES = 1000

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def test_mapa_ubica_las_cinco_terminales_y_los_tramos(con):
    r = VISTAS["red.mapa"]["fn"](con, {})
    m = r["mapa"]
    assert sorted(t["codigo"] for t in m["terminales"]) == ["CTM", "CUN", "PAL", "POX", "PRG"]
    assert len(m["tramos"]) == 9 and not m["sin_ubicacion"]
    assert all(0 < t["x"] < m["ancho"] and 0 < t["y"] < m["alto"] for t in m["terminales"])
    xy = {t["codigo"]: (t["x"], t["y"]) for t in m["terminales"]}
    assert xy["PAL"][0] < xy["POX"][0] < xy["CUN"][0]           # oeste a este
    assert xy["PRG"][1] < xy["POX"][1] < xy["CTM"][1]           # norte a sur

def test_indicadores_por_terminal(con):
    datos = {d["codigo"]: d for d in red.indicadores(con)}
    pox = datos["POX"]
    total = con.execute("""SELECT COUNT(*) FROM carro c JOIN via v ON v.id=c.via_id JOIN estacion e ON e.id=v.estacion_id
                           WHERE e.codigo='POX' AND c.en_linea=1""").fetchone()[0]
    assert pox["carros"] == total and pox["cargados"] + pox["vacios"] == total
    assert 0 < pox["ocupacion"] <= 100 and pox["permanencia"] is not None
    assert datos["PRG"]["carros"] == 0 and datos["PRG"]["ocupacion"] == 0

def test_retencion_se_cuenta_en_su_terminal(con):
    carro = con.execute("""SELECT c.id FROM carro c JOIN via v ON v.id=c.via_id JOIN estacion e ON e.id=v.estacion_id
                           WHERE e.codigo='CUN' LIMIT 1""").fetchone()["id"]
    antes = {d["codigo"]: d["retenidos"] for d in red.indicadores(con)}["CUN"]
    con.execute("INSERT INTO retencion(tipo,carro_id,motivo,creada_en) VALUES('cliente',?,'prueba','2026-01-01')", (carro,))
    assert {d["codigo"]: d["retenidos"] for d in red.indicadores(con)}["CUN"] == antes + 1

def test_estacion_fuera_del_esquema_va_en_la_tabla(con):
    con.execute("INSERT INTO estacion(codigo,nombre) VALUES('OTR','OTRA ESTACION')")
    eid = con.execute("SELECT id FROM estacion WHERE codigo='OTR'").fetchone()["id"]
    con.execute("INSERT INTO via(estacion_id,codigo,nombre,tipo,longitud_m) VALUES(?,'V1','Vía 1','recepcion',100)", (eid,))
    r = VISTAS["red.mapa"]["fn"](con, {})
    assert "OTR" in r["mapa"]["sin_ubicacion"] and any(f["Terminal"] == "OTR" for f in r["filas"])
