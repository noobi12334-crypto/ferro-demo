import json
import re
import sqlite3
import threading
from pathlib import Path

import pytest

from app import db, simulacion
from app.main import crear_servidor
from app.nucleo import ReglaError, VISTAS, ejecutar
from tests.test_sistema import CLAVE, pedir

ADMIN = {"nombre": "admin", "rol": "admin"}

@pytest.fixture
def srv(tmp_path):
    db.ITERACIONES = 1000
    s = crear_servidor(tmp_path / "real.db", CLAVE, puerto=0, respaldo_automatico=False)
    h = threading.Thread(target=s.serve_forever, daemon=True); h.start()
    yield f"http://127.0.0.1:{s.server_address[1]}", tmp_path
    s.shutdown(); s.server_close(); h.join(5)

def entrar(url, usuario="admin"):
    _, cab, _ = pedir(url + "/api/entrar", {"usuario": usuario, "clave": CLAVE})
    return cab["set-cookie"].split(";")[0]

def contar(ruta, sql):
    con = sqlite3.connect(ruta)
    try:
        return con.execute(sql).fetchone()[0]
    finally:
        con.close()

def test_practica_no_escribe_en_la_base_real(srv):
    url, carpeta = srv
    real = carpeta / "real.db"
    galleta = entrar(url)
    antes = contar(real, "SELECT COUNT(*) FROM mensaje_edi")
    assert json.loads(pedir(url + "/api/menu", cookie=galleta)[2])["practica"] is False
    assert pedir(url + "/api/practica", {"accion": "entrar"}, galleta)[0] == 200
    menu = json.loads(pedir(url + "/api/menu", cookie=galleta)[2])
    assert menu["practica"] is True and menu["ferrocarril"].startswith("PRÁCTICA")
    ids = [m["id"] for m in menu["modulos"]]
    assert "simulacion" in ids and "seguridad" not in ids and "utilerias" not in ids
    estado, _, texto = pedir(url + "/api/accion/simulacion.llegada_418", {}, galleta)
    assert estado == 200, texto
    practica = carpeta / "simulacion" / "real-admin.db"
    assert contar(practica, "SELECT COUNT(*) FROM mensaje_edi") == 1
    assert contar(real, "SELECT COUNT(*) FROM mensaje_edi") == antes            # la real no cambió
    assert contar(real, "SELECT COUNT(*) FROM bitacora WHERE accion='practica_entrar'") == 1
    # en práctica no se usan seguridad ni respaldos
    assert pedir(url + "/api/vista/seguridad.usuarios", cookie=galleta)[0] == 403
    assert pedir(url + "/api/accion/utilerias.respaldar", {}, galleta)[0] == 403
    # otra persona sigue en la operación real
    otra = entrar(url, "mesa")
    assert json.loads(pedir(url + "/api/menu", cookie=otra)[2])["practica"] is False
    # salir regresa a la real
    pedir(url + "/api/practica", {"accion": "salir"}, galleta)
    assert json.loads(pedir(url + "/api/menu", cookie=galleta)[2])["practica"] is False
    assert pedir(url + "/api/accion/simulacion.llegada_418", {}, galleta)[0] == 409       # solo en práctica

def test_reiniciar_deja_la_practica_como_nueva(srv):
    url, carpeta = srv
    galleta = entrar(url)
    pedir(url + "/api/practica", {"accion": "entrar"}, galleta)
    pedir(url + "/api/accion/simulacion.llegada_418", {}, galleta)
    practica = carpeta / "simulacion" / "real-admin.db"
    assert contar(practica, "SELECT COUNT(*) FROM mensaje_edi") == 1
    pedir(url + "/api/practica", {"accion": "reiniciar"}, galleta)
    assert contar(practica, "SELECT COUNT(*) FROM mensaje_edi") == 0
    assert (carpeta / "real.db").exists()

def test_no_usa_un_archivo_ajeno_en_la_carpeta(tmp_path):
    db.ITERACIONES = 1000
    ajeno = simulacion.ruta_practica(tmp_path / "real.db", "admin")
    ajeno.parent.mkdir()
    con = db.conectar(ajeno); db.inicializar(con, "Prueba-Segura-1"); con.close()      # una base sin la marca
    with pytest.raises(ReglaError, match="no es una base de práctica"):
        simulacion.abrir(tmp_path / "real.db", "admin")
    with pytest.raises(ReglaError, match="no se borra"):
        simulacion.reiniciar(tmp_path / "real.db", "admin")
    assert ajeno.exists()
    assert simulacion.ruta_practica(tmp_path / "real.db", "../../x").name == "real-x.db"

@pytest.fixture
def practica(tmp_path):
    db.ITERACIONES = 1000
    con = simulacion.abrir(tmp_path / "real.db", "admin")
    yield con
    con.close()

def test_ejercicio_de_418_con_errores_y_correccion(practica):
    con = practica
    vista = VISTAS["simulacion.ejercicios"]["fn"]
    assert vista(con, {})["filas"][3]["Estado"] == "Pendiente"
    with pytest.raises(ReglaError, match="Empezar"):
        ejecutar(con, ADMIN, "simulacion.comprobar", {"id": 4})
    ejecutar(con, ADMIN, "simulacion.empezar", {"id": 4})
    assert "Aún no" in ejecutar(con, ADMIN, "simulacion.comprobar", {"id": 4})["mensaje"]
    r = ejecutar(con, ADMIN, "simulacion.llegada_418", {"con_errores": True})
    m = con.execute("SELECT * FROM mensaje_edi WHERE id=?", (r["ir"],)).fetchone()
    assert m["estado"] == "con_errores"
    bien = re.sub(r"SE\*\d+\*", "SE*14*", m["original"])
    ejecutar(con, ADMIN, "edi.corregir", {"id": m["id"], "mensaje": bien, "motivo": "práctica"})
    assert "completado" in ejecutar(con, ADMIN, "simulacion.comprobar", {"id": 4})["mensaje"]
    fila = vista(con, {})["filas"][3]
    assert fila["Estado"] == "Completado" and fila["Intentos"] == 2

def test_ejercicio_recibir_tren_de_intercambio(practica):
    con = practica
    ejecutar(con, ADMIN, "simulacion.empezar", {"id": 3})
    r = ejecutar(con, ADMIN, "simulacion.llegada_418", {})
    assert con.execute("SELECT estado FROM mensaje_edi WHERE id=?", (r["ir"],)).fetchone()["estado"] == "procesado"
    tren = con.execute("SELECT * FROM tren WHERE direccion='entrada' AND estado='anticipado' ORDER BY id DESC").fetchone()
    via = con.execute("SELECT v.id FROM via v ORDER BY v.longitud_m DESC").fetchone()["id"]
    ejecutar(con, ADMIN, "trenes.recibir", {"id": tren["id"], "via_id": via, "longitud_m": 18})
    assert "completado" in ejecutar(con, ADMIN, "simulacion.comprobar", {"id": 3})["mensaje"]

def test_vista_en_la_operacion_real_avisa(tmp_path):
    db.ITERACIONES = 1000
    con = db.conectar(tmp_path / "real.db"); db.inicializar(con, "Prueba-Segura-1")
    r = VISTAS["simulacion.ejercicios"]["fn"](con, {})
    assert "Practicar" in r["filas"][0]["Aviso"]
    with pytest.raises(ReglaError, match="modo práctica"):
        ejecutar(con, ADMIN, "simulacion.empezar", {"id": 1})
    con.close()
