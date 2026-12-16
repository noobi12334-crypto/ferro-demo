import json
from datetime import date, datetime, timedelta, timezone

import pytest

from app import db, tablero
from app.main import Aplicacion
from app.nucleo import VISTAS, ReglaError, ejecutar

CLAVE = "Prueba-Segura-1"
db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}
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

def ind(r, ident):
    return next(i for g in r["grupos"] for i in g["indicadores"] if i["id"] == ident)

def calc(app, con, u=ADMIN, **f):
    return tablero.calcular(con, u, {k: str(v) for k, v in f.items()}, ruta_db=app.ruta_db)

def est(con, cod):
    return con.execute("SELECT id FROM estacion WHERE codigo=?", (cod,)).fetchone()[0]

def test_los_23_indicadores_con_origen_hora_y_destino(app, con):
    r = calc(app, con)
    todos = [i for g in r["grupos"] for i in g["indicadores"]]
    assert len(todos) == 23 and len({i["id"] for i in todos}) == 23
    for i in todos:
        assert i["origen"] and i["ir"]["modulo"] and i["no_usa"] == []
        assert i["ir"].get("vista") in VISTAS, i["id"]                # cada tarjeta abre una pantalla que existe
    assert r["periodo"].endswith("todo el día") and "RC2" in r["sincronizacion"] and r["practica"] is False

def test_carros_cuadran_con_el_inventario(app, con):
    r = calc(app, con)
    inv = VISTAS["patio.inventario"]["fn"](con, {})
    resumen = dict(inv["resumen"])
    assert ind(r, "total")["valor"] == resumen["Carros"]
    assert ind(r, "cargados")["valor"] == resumen["Cargados"] and ind(r, "vacios")["valor"] == resumen["Vacíos"]
    assert ind(r, "mantenimiento")["valor"] == resumen["Mal orden"]
    pox = est(con, "POX")
    r = calc(app, con, estacion=pox, estado="cargado")
    assert ind(r, "total")["valor"] == dict(VISTAS["patio.inventario"]["fn"](con, {"estacion": pox, "estado": 1})["resumen"])["Cargados"]
    assert ind(r, "cargados")["ir"]["filtros"] == {"estacion": str(pox), "estado": "1"}
    assert ind(r, "disponibles")["valor"] == 0                         # un carro cargado no está disponible

def test_filtros_que_no_aplican_se_dicen(app, con):
    r = calc(app, con, turno=1, cliente=con.execute("SELECT MIN(id) FROM cliente").fetchone()[0])
    assert "Turno" in ind(r, "total")["no_usa"] and "Cliente" not in ind(r, "total")["no_usa"]
    assert ind(r, "recibidos")["no_usa"] == ["Cliente"] and "Turno" not in ind(r, "edi_procesados")["no_usa"]
    assert "turno 1 (06:00 a 14:00)" in r["periodo"]

def test_periodo_trenes_recibidos_y_entregados(app, con):
    pox = est(con, "POX")
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ayer = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    for ident, cuando in (("HOY", ahora), ("AYER", ayer)):
        con.execute("""INSERT INTO tren(identificacion, direccion, ferrocarril, estacion_id, estado, creado_en, recibido_en)
                       VALUES (?, 'entrada', 'SOCD', ?, 'recibido', ?, ?)""", (ident, pox, cuando, cuando))
    assert ind(calc(app, con), "recibidos")["valor"] == 1
    assert ind(calc(app, con, fecha=(date.today() - timedelta(days=1)).isoformat()), "recibidos")["valor"] == 1
    assert ind(calc(app, con, estacion=est(con, "CUN")), "recibidos")["valor"] == 0
    with pytest.raises(ReglaError, match="Fecha no válida"):
        calc(app, con, fecha="mañana")
    with pytest.raises(ReglaError, match="Turno no válido"):
        calc(app, con, turno=9)

def test_turno_de_noche_cruza_la_medianoche(app, con):
    desde, hasta, texto = tablero.periodo(con, {"fecha": "2026-03-10", "turno": "3"})
    assert "22:00 a 06:00" in texto
    d, h = datetime.fromisoformat(desde).astimezone(), datetime.fromisoformat(hasta).astimezone()
    assert (h - d) == timedelta(hours=8) and h.day == 11

def test_filtro_por_tren(app, con):
    from app.patio import patio_grafico
    aptos = [c["id"] for v in patio_grafico(con, est(con, "POX"))["vias"] for c in v["carros"] if not c["no_sale"]][:3]
    t = ejecutar(con, PATIO, "trenes.armar", {"identificacion": "T-1", "ferrocarril": "SOCD", "carros": json.dumps(aptos)})["tren"]
    loco = con.execute("SELECT id FROM locomotora WHERE numero='2001'").fetchone()[0]
    ejecutar(con, PATIO, "trenes.asignar_locomotora", {"id": t, "locomotora_id": loco, "papel": "lider"})
    r = calc(app, con, tren=t)
    assert ind(r, "total")["valor"] == 3 and ind(r, "activos")["valor"] == 1
    assert ind(r, "locomotoras")["valor"] == 1 and ind(r, "locomotoras")["titulo"] == "Locomotoras del tren"
    assert ind(calc(app, con), "locomotoras")["valor"] == 2             # la asignada ya no está disponible
    with pytest.raises(ReglaError, match="no existe"):
        calc(app, con, tren=99999)

def test_usuario_solo_para_supervision_y_capacitacion(app, con):
    assert "usuario" not in calc(app, con, u=CONSULTA)["opciones"]
    with pytest.raises(ReglaError, match="supervisión"):
        calc(app, con, u=CONSULTA, usuario="mesa")
    assert ind(calc(app, con), "capacitacion")["valor"] == "sin datos"
    from app import simulacion
    p = simulacion.abrir(app.ruta_db, "mesa")
    p.execute("INSERT INTO sim_ejercicio(id, iniciado_en, base, completado_en, intentos) VALUES (1, '2026-01-01', '{}', '2026-01-01', 1)")
    p.close()
    total = len(simulacion.EJERCICIOS)
    assert ind(calc(app, con), "capacitacion")["detalle"].startswith(f"1 de {total} ejercicios · 1 persona")
    assert ind(calc(app, con, usuario="admin"), "capacitacion")["valor"] == "sin datos"
    assert ind(calc(app, con, u=PATIO, usuario="mesa"), "capacitacion")["valor"] == f"{round(100 / total)} %"

def test_api_pide_sesion_y_no_escribe(app, con):
    assert app.atender("GET", "/api/tablero", {}, None).estado == 401
    app.sesiones["t"] = {"nombre": "consulta", "expira": 9e12}
    antes = con.execute("SELECT COUNT(*) FROM bitacora").fetchone()[0]
    r = app.atender("GET", "/api/tablero?estacion=1&tipo=furgon&nada=x", {"Cookie": "sesion=t"}, None)
    d = json.loads(r.cuerpo)
    assert r.estado == 200 and d["filtros"] == {"estacion": "1", "tipo": "furgon"}      # filtros desconocidos se ignoran
    assert con.execute("SELECT COUNT(*) FROM bitacora").fetchone()[0] == antes
    assert app.atender("GET", "/api/tablero?estado=volando", {"Cookie": "sesion=t"}, None).estado == 400
