import base64, json

import pytest

from app import db
from app.inspeccion import PUNTOS
from app.main import Aplicacion, crear_servidor     # noqa: F401  registra todas las vistas y acciones
from app.nucleo import VISTAS, ReglaError, ejecutar

db.ITERACIONES = 1000
MESA = {"nombre": "mesa", "rol": "mesa_carros"}
JPG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"x" * 200).decode()

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def carro(con, numero="1001"):
    return con.execute("SELECT * FROM carro WHERE numero=?", (numero,)).fetchone()

def datos(con, falla=(), **extra):
    d = {"carro_id": carro(con)["id"], "tipo": "salida", **{"p_" + k: ("falla" if k in falla else "bien") for k, _ in PUNTOS}}
    d.update(extra)
    return d

def test_sin_fallas_quita_inspeccion_pendiente(con):
    con.execute("UPDATE carro SET inspeccion_pendiente=1 WHERE numero='1001'")
    r = ejecutar(con, MESA, "patio.inspeccionar", datos(con, fotos=json.dumps([JPG])))
    assert "sin fallas" in r["mensaje"] and "Fotos: 1" in r["mensaje"]
    assert carro(con)["inspeccion_pendiente"] == 0 and carro(con)["mal_orden"] == 0
    fila = VISTAS["patio.inspecciones"]["fn"](con, {"equipo": "DEMO 1001"})["filas"][0]
    assert fila["Resultado"] == "Sin fallas" and fila["Fotos"] == 1 and len(fila["_fotos"]) == 1

def test_falla_pone_mal_orden_con_retencion(con):
    with pytest.raises(ReglaError, match="Observaciones"):
        ejecutar(con, MESA, "patio.inspeccionar", datos(con, falla=("frenos",)))
    r = ejecutar(con, MESA, "patio.inspeccionar", datos(con, falla=("frenos", "ruedas"), nota="manguera rota"))
    assert "mal orden" in r["mensaje"]
    c = carro(con)
    assert c["mal_orden"] == 1
    ret = con.execute("SELECT motivo FROM retencion WHERE carro_id=? AND tipo='mal_orden' AND liberada_en IS NULL", (c["id"],)).fetchone()
    assert "Frenos" in ret["motivo"] and "manguera rota" in ret["motivo"]
    fila = VISTAS["patio.inspecciones"]["fn"](con, {"resultado": "falla"})["filas"][0]
    assert fila["Fallas"] == "Frenos y mangueras de aire, Ruedas, ejes y rodamientos"

def test_falta_un_punto(con):
    d = datos(con); d.pop("p_sellos")
    with pytest.raises(ReglaError, match="Sellos"):
        ejecutar(con, MESA, "patio.inspeccionar", d)

@pytest.mark.parametrize("fotos, error", [
    (json.dumps([JPG] * 4), "Máximo 3"),
    (json.dumps(["data:image/jpeg;base64," + base64.b64encode(b"<html>").decode()]), "no es JPG"),
    (json.dumps(["no es una foto"]), "no es una imagen"),
    ("{roto", "dañadas"),
])
def test_fotos_invalidas(con, fotos, error):
    with pytest.raises(ReglaError, match=error):
        ejecutar(con, MESA, "patio.inspeccionar", datos(con, fotos=fotos))

def test_foto_se_sirve_solo_con_sesion(tmp_path):
    app = Aplicacion(tmp_path / "s.db", "Prueba-Segura-1")
    con = db.conectar(tmp_path / "s.db")
    ejecutar(con, MESA, "patio.inspeccionar", datos(con, fotos=json.dumps([JPG])))
    con.commit()
    fid = con.execute("SELECT id FROM inspeccion_foto").fetchone()["id"]
    sin = app.atender("GET", f"/api/foto/{fid}", {}, lambda n: b"")
    assert sin.estado == 401
    cuerpo = json.dumps({"usuario": "admin", "clave": "Prueba-Segura-1"}).encode()
    r = app.atender("POST", "/api/entrar", {"Content-Type": "application/json", "Content-Length": str(len(cuerpo))}, lambda n: cuerpo)
    galleta = dict(r.cabeceras)["Set-Cookie"].split(";")[0]
    con_sesion = app.atender("GET", f"/api/foto/{fid}", {"Cookie": galleta}, lambda n: b"")
    assert con_sesion.estado == 200 and con_sesion.tipo == "image/jpeg" and con_sesion.cuerpo.startswith(b"\xff\xd8\xff")
    con.close()
