import json, threading, urllib.error, urllib.request
import pytest

from app import db
from app.main import crear_servidor
from app.nucleo import VISTAS, ejecutar
from app.patio import buscar_global, detalle_carro, detalle_tren, patio_grafico

CLAVE = "Prueba-Segura-1"
db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}
MESA = {"nombre": "mesa", "rol": "mesa_carros"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, CLAVE)
    yield c
    c.close()

@pytest.fixture
def servidor(tmp_path):
    srv = crear_servidor(tmp_path / "h.db", CLAVE, puerto=0)
    h = threading.Thread(target=srv.serve_forever, daemon=True); h.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown(); srv.server_close(); h.join(5)

def pedir(url, cuerpo=None, cookie=None):
    req = urllib.request.Request(url, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                 headers={"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.headers, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode("utf-8")

def test_patio_grafico_incluye_metricas_para_vista_visual(con):
    d = patio_grafico(con)
    assert d["vias"]
    via_con_carros = next(v for v in d["vias"] if v["carros"])
    assert "peso_bruto_t" in via_con_carros
    c = via_con_carros["carros"][0]
    for campo in ("destino", "peso_bruto_t", "estadia_horas", "estadia_dias", "mov_pendiente", "peligro_clase"):
        assert campo in c
    cargado = next(x for v in d["vias"] for x in v["carros"] if x["cargado"])
    assert cargado["destino"] == "CUN" and cargado["peso_bruto_t"] > 20

def test_detalle_carro_por_id_y_marca(con):
    cid = con.execute("SELECT id FROM carro WHERE numero='1003'").fetchone()["id"]
    por_id = detalle_carro(con, cid)
    por_marca = detalle_carro(con, "DEMO 1003")
    assert por_id["carro"]["id"] == por_marca["carro"]["id"]
    assert por_id["carro"]["estacion"] == "POX"
    assert isinstance(por_id["historial"], list) and len(por_id["historial"]) > 0

def test_detalle_tren_devuelve_consist_y_seguridad(con):
    vid = con.execute("SELECT id FROM via WHERE codigo='R1'").fetchone()["id"]
    r = ejecutar(con, MESA, "trenes.formar", {"identificacion": "TM-TEST", "ferrocarril": "SOCD", "via_id": vid})
    tid = int(r["mensaje"].split("#")[1].split()[0])
    d = detalle_tren(con, tid)
    assert d["tren"]["identificacion"] == "TM-TEST"
    assert len(d["carros"]) >= 1
    assert "incompatibles" in d and "avisos" in d

def test_buscar_global_carros_estaciones_trenes_y_escapa_comodines(con):
    r = buscar_global(con, "1003")
    assert any(c["numero"] == "1003" for c in r["carros"])
    est = buscar_global(con, "POX")
    assert any(e["codigo"] == "POX" for e in est["estaciones"])
    # El comodín % literal no debe devolver todo el catálogo
    raro = buscar_global(con, "%")
    assert raro == {"carros": [], "estaciones": [], "trenes": []}
    assert buscar_global(con, "") == {"carros": [], "estaciones": [], "trenes": []}

def test_retenciones_activas_marca_unidad_intermodal(con):
    uid = con.execute("SELECT id FROM unidad LIMIT 1").fetchone()["id"]
    con.execute("INSERT INTO retencion(tipo,unidad_id,motivo,creada_en) VALUES('rampa',?,'Falta carta','2026-01-01')", (uid,))
    filas_ret = VISTAS["retenciones.activas"]["fn"](con, {})["filas"]
    assert any(f["_es_unidad"] is True for f in filas_ret)

def test_http_nuevos_endpoints_y_drawer_js(servidor):
    assert pedir(servidor + "/drawer.js")[0] == 200
    assert pedir(servidor + "/api/carro/1")[0] == 401
    assert pedir(servidor + "/api/tren/1")[0] == 401
    assert pedir(servidor + "/api/buscar?q=1001")[0] == 401

    _, cab, _ = pedir(servidor + "/api/entrar", {"usuario": "consulta", "clave": CLAVE})
    cookie = cab["set-cookie"].split(";")[0]

    st, _, body = pedir(servidor + "/api/carro/DEMO%201003", cookie=cookie)
    assert st == 200 and json.loads(body)["carro"]["numero"] == "1003"
    assert pedir(servidor + "/api/carro/NOEXISTE999", cookie=cookie)[0] == 404
    assert pedir(servidor + "/api/tren/abc", cookie=cookie)[0] == 404
    assert pedir(servidor + "/api/tren/9999", cookie=cookie)[0] == 404

    st, _, body = pedir(servidor + "/api/buscar?q=POX", cookie=cookie)
    assert st == 200 and json.loads(body)["estaciones"][0]["codigo"] == "POX"
