"""Sesiones que sobreviven al reinicio, segundo factor (TOTP) y conexión cifrada."""
import json, shutil, ssl, threading, time, urllib.request

import pytest

from app import certificado, db, sesiones as ses
from app.main import Aplicacion, crear_servidor
from app.nucleo import ejecutar

CLAVE = "Prueba-Segura-1"
db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}

def pedir(app, ruta, cuerpo=None, token=None, remoto=False):
    cab = {"Cookie": f"sesion={token}"} if token else {}
    if cuerpo is None:
        return app.atender("GET", ruta, cab, None, remoto=remoto)
    datos = json.dumps(cuerpo).encode()
    cab.update({"Content-Type": "application/json", "Content-Length": str(len(datos))})
    return app.atender("POST", ruta, cab, lambda n: datos, remoto=remoto)

def entrar(app, usuario="admin", clave=CLAVE, **extra):
    r = pedir(app, "/api/entrar", {"usuario": usuario, "clave": clave, **extra})
    galleta = dict(r.cabeceras).get("Set-Cookie", "")
    return r, galleta.split(";")[0].split("=", 1)[1] if galleta else None

def datos(r):
    return json.loads(r.cuerpo)

@pytest.fixture
def app(tmp_path):
    return Aplicacion(tmp_path / "a.db", CLAVE)

def test_la_sesion_sobrevive_al_reinicio_y_solo_se_guarda_su_huella(app, tmp_path):
    _, token = entrar(app)
    otra = Aplicacion(tmp_path / "a.db", CLAVE)              # como si se cerrara y volviera a abrir el programa
    assert pedir(otra, "/api/menu", token=token).estado == 200
    con = db.conectar(tmp_path / "a.db")
    guardado = con.execute("SELECT * FROM sesion").fetchall()
    assert len(guardado) == 1 and token not in json.dumps([dict(r) for r in guardado])
    assert guardado[0]["huella"] == ses.huella(token)
    pedir(otra, "/api/salir", {}, token=token)
    assert pedir(app, "/api/menu", token=token).estado == 401
    con.close()

def test_sesion_vencida_y_practica_se_recuerda(app, tmp_path):
    _, token = entrar(app)
    pedir(app, "/api/practica", {"accion": "entrar"}, token=token)
    assert Aplicacion(tmp_path / "a.db", CLAVE).sesiones[token]["practica"] is True
    con = db.conectar(tmp_path / "a.db")
    con.execute("UPDATE sesion SET expira=?", (time.time() - 1,))
    assert pedir(app, "/api/menu", token=token).estado == 401
    assert not con.execute("SELECT 1 FROM sesion").fetchone()           # la vencida se borró
    con.close()

def test_cambiar_contrasena_cierra_las_demas_sesiones(app):
    _, t1 = entrar(app)
    _, t2 = entrar(app)
    r = pedir(app, "/api/accion/seguridad.mi_clave", {"clave_actual": CLAVE, "clave": "Otra-Clave-2027"}, token=t1)
    assert r.estado == 200
    assert pedir(app, "/api/menu", token=t1).estado == 200 and pedir(app, "/api/menu", token=t2).estado == 401
    _, t3 = entrar(app, "mesa")
    con = db.conectar(app.ruta_db)
    mesa = con.execute("SELECT id FROM usuario WHERE nombre='mesa'").fetchone()["id"]
    msg = ejecutar(con, ADMIN, "seguridad.restablecer", {"id": mesa, "clave": "Mesa-Nueva-2027"})["mensaje"]
    assert "1 sesión" in msg and pedir(app, "/api/menu", token=t3).estado == 401
    _, t4 = entrar(app, "mesa", "Mesa-Nueva-2027")
    ejecutar(con, ADMIN, "seguridad.activar", {"id": mesa})                # desactivar también cierra
    assert not con.execute("SELECT 1 FROM sesion WHERE usuario='mesa'").fetchone()
    con.close()

def activar_mfa(app, token):
    secreto = datos(pedir(app, "/api/acceso", {"accion": "preparar", "clave": CLAVE}, token=token))["secreto"].replace(" ", "")
    r = pedir(app, "/api/acceso", {"accion": "confirmar", "codigo": ses.codigo(secreto)}, token=token)
    assert r.estado == 200
    return secreto, datos(r)["respaldo"]

def test_segundo_factor_completo(app):
    _, token = entrar(app)
    assert pedir(app, "/api/acceso", {"accion": "preparar", "clave": "mala"}, token=token).estado == 400
    secreto, respaldo = activar_mfa(app, token)
    assert len(respaldo) == 8 and datos(pedir(app, "/api/menu", token=token))["mfa"] is True
    r, t = entrar(app)                                   # contraseña sola ya no basta
    assert r.estado == 401 and datos(r)["mfa"] and t is None
    r, t = entrar(app, codigo="000000" if ses.codigo(secreto) != "000000" else "111111")
    assert r.estado == 401 and t is None
    # el código con el que se activó ya se usó: no vale otra vez (contra repetición)
    r, t = entrar(app, codigo=ses.codigo(secreto))
    assert r.estado == 401
    r, t = entrar(app, codigo=ses.codigo(secreto, time.time() + 30))   # el siguiente, dentro del margen de reloj
    assert r.estado == 200 and t
    r, t = entrar(app, codigo=respaldo[0])               # código de respaldo: una sola vez
    assert r.estado == 200
    assert entrar(app, codigo=respaldo[0])[0].estado == 401
    assert datos(pedir(app, "/api/acceso", {"accion": "estado"}, token=t))["respaldo"] == 7
    con = db.conectar(app.ruta_db)
    texto = " ".join(f"{r[0]} {r[1]}" for r in con.execute("SELECT accion, detalle FROM bitacora"))
    assert secreto not in texto and respaldo[1] not in texto            # nada secreto en la bitácora
    assert "mfa_activar" in texto and "código de respaldo" in texto
    assert pedir(app, "/api/acceso", {"accion": "quitar", "clave": CLAVE, "codigo": "123"}, token=t).estado == 400
    assert pedir(app, "/api/acceso", {"accion": "quitar", "clave": CLAVE, "codigo": respaldo[1]}, token=t).estado == 200
    assert entrar(app)[0].estado == 200
    con.close()

def test_intentos_con_codigo_tambien_se_limitan(app):
    _, token = entrar(app)
    activar_mfa(app, token)
    for _ in range(5):
        entrar(app, codigo="999999x")
    assert entrar(app, codigo="123456")[0].estado == 429

def test_admin_quita_segundo_factor_y_cierra_sesiones(app):
    _, tm = entrar(app, "mesa")
    activar_mfa(app, tm)
    con = db.conectar(app.ruta_db)
    mesa = con.execute("SELECT id FROM usuario WHERE nombre='mesa'").fetchone()["id"]
    from app.nucleo import VISTAS
    fila = next(f for f in VISTAS["seguridad.usuarios"]["fn"](con, {}) if f["Usuario"] == "mesa")
    assert fila["Segundo factor"] == "Sí" and fila["Sesiones abiertas"] == 1
    assert VISTAS["seguridad.sesiones"]["fn"](con, {})["filas"][0]["Usuario"] == "mesa"
    ejecutar(con, ADMIN, "seguridad.quitar_mfa", {"id": mesa, "motivo": "perdió el teléfono"})
    assert pedir(app, "/api/menu", token=tm).estado == 401
    assert entrar(app, "mesa")[0].estado == 200
    con.close()

def test_acceso_no_se_cambia_en_la_base_de_practica(app):
    _, token = entrar(app)
    pedir(app, "/api/practica", {"accion": "entrar"}, token=token)
    activar_mfa(app, token)                             # aun en práctica, queda en la base real
    con = db.conectar(app.ruta_db)
    assert con.execute("SELECT mfa_secreto FROM usuario WHERE nombre='admin'").fetchone()[0]
    con.close()

@pytest.mark.skipif(not shutil.which("openssl"), reason="sin openssl en este equipo")
def test_https_cifra_y_marca_la_galleta_como_segura(tmp_path):
    cert, llave = certificado.propio(tmp_path / "cert")
    assert certificado.propio(tmp_path / "cert") == (cert, llave)            # no lo regenera sin necesidad
    assert (llave.stat().st_mode & 0o777) == 0o600
    assert len(certificado.huella(cert).split(":")) == 32
    srv = crear_servidor(tmp_path / "h.db", CLAVE, puerto=0, respaldo_automatico=False, https=(cert, llave))
    h = threading.Thread(target=srv.serve_forever, daemon=True); h.start()
    try:
        url = f"https://127.0.0.1:{srv.server_address[1]}"
        ctx = ssl.create_default_context(cafile=str(cert))                    # confía solo en este certificado
        with urllib.request.urlopen(url + "/", context=ctx, timeout=10) as r:
            assert r.status == 200
        cuerpo = json.dumps({"usuario": "admin", "clave": CLAVE}).encode()
        req = urllib.request.Request(url + "/api/entrar", data=cuerpo, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, context=ctx, timeout=10) as r:
            assert "; Secure" in r.headers["Set-Cookie"]
        with pytest.raises(Exception):                                         # sin cifrar no responde
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url.replace("https", "http") + "/", timeout=5)
    finally:
        srv.shutdown(); srv.server_close(); h.join(5)
