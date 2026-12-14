"""Pruebas del control de personal."""
from datetime import datetime, timedelta
import pytest
from app import db
from app.main import Aplicacion
from app.nucleo import VISTAS, ReglaError, ejecutar

JEFE = {"nombre": "patio", "rol": "jefe_patio"}
dia = lambda n: (datetime.now() + timedelta(days=n)).strftime("%Y-%m-%d")
hora = lambda n: (datetime.now() + timedelta(hours=n)).strftime("%Y-%m-%dT%H:%M")

@pytest.fixture
def con(tmp_path):
    Aplicacion(tmp_path / "p.db", "Prueba-Segura-1")
    c = db.conectar(tmp_path / "p.db")
    yield c
    c.close()

def hacer(con, clave, u=JEFE, **d):
    return ejecutar(con, u, "personal." + clave, d)

def persona(con, numero):
    return con.execute("SELECT id FROM persona WHERE numero=?", (numero,)).fetchone()[0]

def tren(con):
    via = con.execute("SELECT id FROM via WHERE codigo='R1'").fetchone()[0]
    ejecutar(con, JEFE, "trenes.formar", {"identificacion": "T1", "ferrocarril": "SOCD", "via_id": via})
    return con.execute("SELECT MAX(id) FROM tren").fetchone()[0]

def test_reglas_de_asignacion(con):
    t = tren(con)
    with pytest.raises(ReglaError, match="habilitación vigente"):
        hacer(con, "asignar", tren_id=t, persona_id=persona(con, "D004"), funcion="maquinista")
    with pytest.raises(ReglaError, match="descanso"):
        hacer(con, "asignar", tren_id=t, persona_id=persona(con, "D005"), funcion="conductor")
    p = persona(con, "D001")
    hacer(con, "asignar", tren_id=t, persona_id=p, funcion="maquinista")
    with pytest.raises(ReglaError, match="ya está asignada"):
        hacer(con, "asignar", tren_id=t, persona_id=p, funcion="maquinista")
    with pytest.raises(ReglaError, match="quítala"):
        hacer(con, "baja", id=p, motivo="prueba")
    hacer(con, "quitar", id=con.execute("SELECT MAX(id) FROM tripulacion").fetchone()[0], motivo="cambio")
    hacer(con, "baja", id=p, motivo="prueba")
    assert "por vencer" in hacer(con, "asignar", tren_id=t, persona_id=persona(con, "D003"), funcion="garrotero")["mensaje"]

def test_alta_habilitacion_y_descanso(con):
    hacer(con, "alta", numero="N-1", nombre="NUEVA PERSONA DEMO", puesto="Conductor")
    p = persona(con, "N-1")
    with pytest.raises(ReglaError, match="ese número"):
        hacer(con, "alta", numero="N-1", nombre="OTRA", puesto="Conductor")
    t = tren(con)
    with pytest.raises(ReglaError, match="habilitación vigente"):
        hacer(con, "asignar", tren_id=t, persona_id=p, funcion="conductor")
    hacer(con, "habilitar", persona_id=p, nombre="Demo", vence=dia(90))
    with pytest.raises(ReglaError, match="después de empezar"):
        hacer(con, "descanso", persona_id=p, desde=hora(2), hasta=hora(1))
    with pytest.raises(ReglaError, match="Fecha y hora"):
        hacer(con, "descanso", persona_id=p, desde="mañana", hasta=hora(1))
    hacer(con, "descanso", persona_id=p, desde=hora(-1), hasta=hora(5))
    with pytest.raises(ReglaError, match="descanso"):
        hacer(con, "asignar", tren_id=t, persona_id=p, funcion="conductor")
    hacer(con, "anular_descanso", id=con.execute("SELECT MAX(id) FROM descanso").fetchone()[0], motivo="error de captura")
    hacer(con, "asignar", tren_id=t, persona_id=p, funcion="conductor")
    fila = next(r for r in VISTAS["personal.personal"]["fn"](con, {})["filas"] if r["No."] == "N-1")
    assert fila["Situación"] == "Asignada a tren"

def test_solo_supervision_ve_al_personal(tmp_path):
    app = Aplicacion(tmp_path / "s.db", "Prueba-Segura-1")
    for usuario, esperado in [("patio", 200), ("admin", 200), ("consulta", 403), ("mesa", 403)]:
        app.sesiones["t"] = {"nombre": usuario, "expira": 9e12}
        for ruta in ("/api/vista/personal.personal", "/api/formulario/personal.asignar"):
            assert app.atender("GET", ruta, {"Cookie": "sesion=t"}, None).estado == esperado, (usuario, ruta)

def test_una_base_anterior_recibe_las_tablas_sin_perder_datos(tmp_path):
    Aplicacion(tmp_path / "v.db", "Prueba-Segura-1")
    c = db.conectar(tmp_path / "v.db")
    for t in ("tripulacion", "descanso", "habilitacion", "persona"):
        c.execute(f"DROP TABLE {t}")          # como quedó una base de la versión anterior
    c.execute("UPDATE estacion SET nombre='MI PATIO' WHERE codigo='NTE'")
    c.close()
    for _ in range(2):                        # abrir dos veces no duplica nada
        Aplicacion(tmp_path / "v.db", "Prueba-Segura-1")
    c = db.conectar(tmp_path / "v.db")
    assert c.execute("SELECT COUNT(*) FROM persona").fetchone()[0] == 6
    assert c.execute("SELECT nombre FROM estacion WHERE codigo='NTE'").fetchone()[0] == "MI PATIO"
    c.close()

def test_el_asistente_dice_donde_esta_y_que_no_incluye(con):
    from app.asistente import responder
    admin = {"nombre": "admin", "rol": "admin"}
    r = responder(con, admin, "no veo el control de personal en la interfaz")
    assert "Dónde está el control de personal" in r["texto"] and r["botones"][0]["modulo"] == "personal"
    r = responder(con, {"nombre": "mesa", "rol": "mesa_carros"}, "donde está el control de personal")
    assert "no puede" in r["nota"] and not r["botones"]
    assert "todavía no está" in responder(con, admin, "vacaciones del personal")["texto"]
