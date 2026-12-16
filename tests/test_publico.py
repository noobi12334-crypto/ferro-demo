"""Versión pública detrás de un proxy con HTTPS (Render): nombres permitidos, clave del admin y marca neutral."""
import http.client, json, threading
import pytest
from app.main import crear_servidor

CLAVE_ADMIN = "Clave-Admin-Prueba-2026"

@pytest.fixture
def servidor(tmp_path, monkeypatch):
    monkeypatch.setenv("FERRO_MARCA", "neutral")
    srv = crear_servidor(tmp_path / "p.db", puerto=0, respaldo_automatico=False, publico=["demo.example"], clave_admin=CLAVE_ADMIN)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    yield srv.server_address[1]
    srv.shutdown(); srv.server_close()

def pedir(puerto, metodo, ruta, cuerpo=None, host="demo.example", proto="https"):
    c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=10)
    cab = {"Host": host, "X-Forwarded-Proto": proto}
    if cuerpo is not None:
        cab["Content-Type"] = "application/json"
    c.request(metodo, ruta, json.dumps(cuerpo) if cuerpo is not None else None, cab)
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read().decode()

def test_nombres_y_https(servidor):
    assert pedir(servidor, "GET", "/", host="otro.example")[0] == 403
    assert pedir(servidor, "GET", "/", proto="http")[0] == 403
    assert pedir(servidor, "GET", "/salud", host="10.0.0.5")[0] == 200
    estado, cab, html = pedir(servidor, "GET", "/")
    assert estado == 200 and "Strict-Transport-Security" in cab
    assert "<title>FerroGestión" in html and "Tren Maya · Gestión" not in html
    assert pedir(servidor, "GET", "/marca.css")[2].startswith("/* versión pública")

def test_solo_admin_con_su_clave(servidor):
    estado, cab, _ = pedir(servidor, "POST", "/api/entrar", {"usuario": "admin", "clave": CLAVE_ADMIN})
    assert estado == 200 and "Secure" in cab["Set-Cookie"]
    assert pedir(servidor, "POST", "/api/entrar", {"usuario": "patio", "clave": CLAVE_ADMIN})[0] == 401
