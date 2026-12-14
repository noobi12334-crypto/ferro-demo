"""Pruebas del asistente y de los textos de ayuda."""
import pytest
from app import asistente, db
from app.ayuda_textos import TAREAS
from app.main import Aplicacion
from app.nucleo import ACCIONES, PERMISOS, VISTAS

ADMIN, CONSULTA = {"nombre": "admin", "rol": "admin"}, {"nombre": "consulta", "rol": "consulta"}

@pytest.fixture
def con(tmp_path):
    Aplicacion(tmp_path / "a.db", "Prueba-Segura-1")
    c = db.conectar(tmp_path / "a.db")
    yield c
    c.close()

def preguntar(con, texto, usuario=ADMIN, pantalla="patio"):
    return asistente.responder(con, usuario, texto, pantalla)

@pytest.mark.parametrize("pregunta,titulo", [
    ("¿Cómo muevo un carro?", "Mover un carro"), ("como cambio un vagón de vía", "Mover un carro"),
    ("¿Cómo hago una guía?", "Crear una guía"), ("necesito anular una guia", "Corregir o anular una guía"),
    ("como armo un tren", "Armar un tren"), ("llegó un tren, qué hago", "Recibir un tren"),
    ("como libero un carro retenido", "Liberar un carro"), ("como detengo un carro", "Detener un carro"),
    ("el carro está descompuesto", "Marcar o liberar un carro en mal orden"),
    ("como registro que cargaron un carro", "Registrar la carga"), ("como hago un pedido de carros", "Crear un pedido"),
    ("quiero descargar en excel", "Sacar un reporte"), ("como cambio mi contraseña", "Cambiar mi contraseña")])
def test_elige_la_respuesta(con, pregunta, titulo):
    assert preguntar(con, pregunta)["texto"].startswith(titulo)

def test_glosario_pantalla_e_inventario(con):
    assert preguntar(con, "¿Qué es mal orden?")["texto"].startswith("Mal orden:")
    assert "7 dígitos" in preguntar(con, "que significa STCC")["texto"]
    assert "vía R1" in preguntar(con, "¿Dónde está DEMO 1003?")["texto"]
    assert "carros en línea" in preguntar(con, "cuantos carros hay")["texto"]
    assert preguntar(con, "que hago aqui")["texto"].startswith("Muestra dónde está")
    assert "No encontré un carro" in preguntar(con, "donde está ZZZ 9999")["texto"]

@pytest.mark.parametrize("pregunta", ["cual es la capital de francia", "cuéntame un chiste", "asdfgh", "como hago"])
def test_si_no_sabe_lo_dice(con, pregunta):
    r = preguntar(con, pregunta)
    assert r["texto"].startswith("No tengo una respuesta segura") and not r["botones"]

def test_no_autoriza_ni_atiende_emergencias(con):
    assert "autorizamos" in preguntar(con, "¿puedo autorizar que avance el tren?")["texto"]
    r = preguntar(con, "hay un derrame en la vía")
    assert "emergencia" in r["texto"] and not r["botones"]

def test_respeta_el_puesto_y_no_cambia_datos(con):
    foto = lambda: [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("movimiento", "bitacora", "retencion", "guia")]
    antes, cambios = foto(), con.total_changes
    r = preguntar(con, "como muevo un carro", CONSULTA)
    assert not r["botones"] and "no puede hacer esto" in r["nota"]
    for p in ("mueve el DEMO 1003 a la vía C1", "libera todas las retenciones", "borra el carro 1002"):
        preguntar(con, p)
    assert foto() == antes and con.total_changes == cambios

def test_pregunta_vacia(con):
    with pytest.raises(Exception, match="Escribe tu pregunta"):
        preguntar(con, "   ")

def test_los_textos_apuntan_a_pantallas_y_operaciones_que_existen():
    for t in TAREAS:
        assert t["permiso"] in PERMISOS, t["id"]
        assert t["vista"] in VISTAS or t["vista"] in ("grafico", "inicio"), t["id"]
        assert t["accion"] is None or (t["accion"] in ACCIONES and ACCIONES[t["accion"]]["permiso"] == t["permiso"]
                                       or t["permiso"] == "ver"), t["id"]

def test_la_ayuda_pide_sesion(tmp_path):
    app = Aplicacion(tmp_path / "b.db", "Prueba-Segura-1")
    assert app.atender("GET", "/api/ayuda", {}, None).estado == 401
    cab = {"Content-Type": "application/json", "Content-Length": "2"}
    assert app.atender("POST", "/api/asistente", cab, lambda n: b"{}").estado == 401
    assert app.atender("GET", "/ayuda.js", {}, None).estado == 200
