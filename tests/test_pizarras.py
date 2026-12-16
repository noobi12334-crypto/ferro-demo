import json
from datetime import datetime, timedelta, timezone

import pytest

from app import db, pizarras
from app.main import Aplicacion
from app.nucleo import VISTAS, ReglaError, ejecutar
from app.patio import patio_grafico

CLAVE = "Prueba-Segura-1"
db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}
MESA = {"nombre": "mesa", "rol": "mesa_carros"}
CONSULTA = {"nombre": "consulta", "rol": "consulta"}

@pytest.fixture
def app(tmp_path):
    return Aplicacion(tmp_path / "p.db", CLAVE)

@pytest.fixture
def con(app):
    c = db.conectar(app.ruta_db)
    yield c
    c.close()

def panel(con, pid, est=None, u=CONSULTA):
    p = dict(con.execute("SELECT * FROM pizarra WHERE id=1").fetchone())
    p["estacion_id"] = est
    return next(x for x in pizarras.leer(con, p, u)["paneles"] if x["id"] == pid)

def estacion(con, cod):
    return con.execute("SELECT id FROM estacion WHERE codigo=?", (cod,)).fetchone()[0]

def tren(con, ident, estado, est, ferro="SOCD", eta=None, recibido=None):
    return con.execute("""INSERT INTO tren(identificacion, direccion, ferrocarril, estacion_id, estado, eta, creado_en, recibido_en)
                          VALUES (?, 'entrada', ?, ?, ?, ?, '2026-01-01T00:00:00+00:00', ?) RETURNING id""",
                       (ident, ferro, est, estado, eta, recibido)).fetchone()[0]

def test_pizarras_de_inicio_y_los_doce_paneles(con):
    ps = VISTAS["pizarra.pizarras"]["fn"](con, {})
    assert [p["Pizarra"] for p in ps] == ["Operación general", "Trenes e intercambios"]
    general = pizarras.leer(con, pizarras.una_pizarra(con, 1), CONSULTA)
    assert [p["id"] for p in general["paneles"]] == list(pizarras.PANELES) and len(general["paneles"]) == 12
    assert general["area"] == "Toda la red" and general["practica"] is False

def test_trenes_programados_pendientes_recibidos_e_intercambios(con):
    pox, cun = estacion(con, "POX"), estacion(con, "CUN")
    luego = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
    antes = (datetime.now() - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
    tren(con, "LLEGA-1", "anticipado", pox, eta=luego)
    tren(con, "TARDE-1", "anticipado", cun, eta=antes)
    tren(con, "YA-1", "recibido", pox, recibido=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    assert [f[0] for f in panel(con, "trenes_programados")["filas"]] == ["LLEGA-1"]
    pend = panel(con, "trenes_pendientes")
    assert pend["nivel"] == "aviso" and any("ETA vencida" in f[1] for f in pend["filas"])
    assert [f[0] for f in panel(con, "trenes_recibidos")["filas"]] == ["YA-1"]
    inter = panel(con, "intercambios")
    assert inter["filas"] == [["SOCD", 2, 0, 0]]
    assert panel(con, "turno")["filas"][1] == ["Trenes recibidos", 1]
    # filtro por área: Poxilá no ve el tren de Cancún
    assert panel(con, "trenes_pendientes", est=pox)["cifra"] == 0
    assert panel(con, "intercambios", est=pox)["filas"] == [["SOCD", 1, 0, 0]]

def test_despachar_y_recibir_guardan_la_hora(con):
    aptos = [c["id"] for v in patio_grafico(con, estacion(con, "POX"))["vias"] for c in v["carros"] if not c["no_sale"]][:2]
    t = ejecutar(con, MESA, "trenes.armar", {"identificacion": "S-1", "ferrocarril": "SOCD", "carros": json.dumps(aptos)})["tren"]
    ejecutar(con, ADMIN, "trenes.despachar", {"id": t})
    assert con.execute("SELECT despachado_en FROM tren WHERE id=?", (t,)).fetchone()[0]
    assert panel(con, "turno")["filas"][2] == ["Trenes despachados", 1]

def test_pendientes_ocupacion_alertas_y_edi(con):
    insp, pes = panel(con, "inspeccion"), panel(con, "pesaje")
    assert insp["cifra"] == con.execute("SELECT COUNT(*) FROM carro WHERE en_linea=1 AND inspeccion_pendiente=1 AND via_id IS NOT NULL").fetchone()[0]
    assert pes["cifra"] == len(VISTAS["basculas.pendientes"]["fn"](con, {})["filas"])      # mismo criterio que Básculas
    oc = panel(con, "ocupacion")
    assert oc["cifra"].endswith("%") and len(oc["filas"]) >= 5
    assert [f[0] for f in panel(con, "ocupacion", est=estacion(con, "POX"))["filas"]] == ["POX"]
    assert panel(con, "alertas", u=ADMIN)["cifra"] >= panel(con, "alertas", u=CONSULTA)["cifra"]     # según el puesto
    assert [f[0] for f in panel(con, "edi")["filas"][:4]] == ["Por autorizar", "Autorizados por enviar", "Por conciliar", "Con errores"]

def test_indicadores_dicen_sin_datos_y_su_formula(con):
    ind = VISTAS["pizarra.indicadores"]["fn"](con, {})
    assert len(ind) == 5 and all(i["Fórmula"] and i["Fuente (tabla)"] and i["Periodo"] for i in ind)
    assert next(i for i in ind if i["Indicador"] == "Trenes recibidos a tiempo")["Valor"] == "sin datos"
    pox = estacion(con, "POX")
    eta = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")      # llegó antes de su ETA
    tren(con, "OK-1", "recibido", pox, eta=eta, recibido=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    tarde = (datetime.now() - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")
    tren(con, "TARDE-2", "recibido", pox, eta=tarde, recibido=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    ind = {i["Indicador"]: i["Valor"] for i in VISTAS["pizarra.indicadores"]["fn"](con, {})}
    assert ind["Trenes recibidos a tiempo"] == "50 %"

def test_inicio_de_turno(con):
    assert pizarras.inicio_turno(con, datetime(2026, 5, 10, 7, 30)) == datetime(2026, 5, 10, 6, 0)
    assert pizarras.inicio_turno(con, datetime(2026, 5, 10, 3, 0)) == datetime(2026, 5, 9, 22, 0)
    con.execute("INSERT INTO parametro(clave, valor) VALUES ('turnos', '07:00,19:00')")
    assert pizarras.inicio_turno(con, datetime(2026, 5, 10, 6, 59)) == datetime(2026, 5, 9, 19, 0)

def test_configurar_valida_y_pide_permiso(con):
    base = {"nombre": "Patio Poxilá", "estacion_id": estacion(con, "POX"), "p_ocupacion": 1, "p_inspeccion": 1, "por_pantalla": "2",
            "rotacion_seg": 15, "texto": "muy_grande", "resolucion": "4k", "actualizar_seg": 30, "tema": "contraste"}
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, MESA, "pizarra.nueva", base)
    with pytest.raises(ReglaError, match="al menos un panel"):
        ejecutar(con, ADMIN, "pizarra.nueva", {**base, "p_ocupacion": 0, "p_inspeccion": 0})
    with pytest.raises(ReglaError, match="15 a 3600"):
        ejecutar(con, ADMIN, "pizarra.nueva", {**base, "actualizar_seg": 2})
    ejecutar(con, ADMIN, "pizarra.nueva", base)
    p = pizarras.una_pizarra(con, con.execute("SELECT MAX(id) FROM pizarra").fetchone()[0])
    datos = pizarras.leer(con, p, CONSULTA)
    assert [x["id"] for x in datos["paneles"]] == ["ocupacion", "inspeccion"]
    assert datos["area"].startswith("POX") and datos["ajustes"]["resolucion"] == "4k" and datos["ajustes"]["por_pantalla"] == 2
    fila = next(f for f in VISTAS["pizarra.pizarras"]["fn"](con, {}) if f["Pizarra"] == "Patio Poxilá")
    assert fila["_valores"]["p_ocupacion"] == 1 and fila["_valores"]["p_edi"] == 0       # el formulario se llena con lo guardado

def test_api_pide_sesion_no_escribe_y_avisa_si_se_quito(app, con):
    assert app.atender("GET", "/api/pizarra/1", {}, None).estado == 401
    assert app.atender("GET", "/pizarra.html", {}, None).estado == 200
    app.sesiones["t"] = {"nombre": "consulta", "expira": 9e12}
    cambios = con.total_changes
    r = app.atender("GET", "/api/pizarra/1", {"Cookie": "sesion=t"}, None)
    assert r.estado == 200 and len(json.loads(r.cuerpo)["paneles"]) == 12
    with db.conectar(app.ruta_db) as otra:
        assert otra.execute("SELECT COUNT(*) FROM bitacora").fetchone()[0] == con.execute("SELECT COUNT(*) FROM bitacora").fetchone()[0]
    assert con.total_changes == cambios
    ejecutar(con, ADMIN, "pizarra.quitar", {"id": 1})
    r = app.atender("GET", "/api/pizarra/1", {"Cookie": "sesion=t"}, None)
    assert r.estado == 404 and "no existe" in json.loads(r.cuerpo)["error"]
    assert app.atender("GET", "/api/pizarra/abc", {"Cookie": "sesion=t"}, None).estado == 404
