import pytest

from app import db
from app.historial import _separar, linea_de_tiempo
from app.main import crear_servidor     # noqa: F401  registra todas las vistas y acciones
from app.nucleo import VISTAS, ejecutar

db.ITERACIONES = 1000
MESA = {"nombre": "mesa", "rol": "mesa_carros"}
PATIO = {"nombre": "patio", "rol": "jefe_patio"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def carro(con, numero):
    return con.execute("SELECT * FROM carro WHERE numero=?", (numero,)).fetchone()

def ver(con, equipo):
    return VISTAS["patio.historial"]["fn"](con, {"equipo": equipo})

def test_separar_marca():
    assert _separar("demo 1003") == ("DEMO", "1003") == _separar("DEMO-1003") == _separar("DEMO1003")
    assert _separar("1003") == (None, None) and _separar("") == (None, None)

def test_sin_equipo_o_inexistente(con):
    assert ver(con, "")["filas"] == []
    assert ver(con, "ZZZ 9")["resumen"][0][0] == "No encontré ese carro"

def test_reune_movimientos_retenciones_y_trenes(con):
    c = carro(con, "1001")
    otra = con.execute("SELECT id FROM via WHERE estacion_id=(SELECT estacion_id FROM via WHERE id=?) AND id<>? AND tipo='clasificacion'",
                       (c["via_id"], c["via_id"])).fetchone()["id"]
    mid = ejecutar(con, MESA, "patio.programar", {"carro_id": c["id"], "destino_id": otra})
    m = con.execute("SELECT id FROM movimiento WHERE carro_id=? AND estado='programado'", (c["id"],)).fetchone()["id"]
    ejecutar(con, PATIO, "patio.confirmar", {"id": m})
    ejecutar(con, MESA, "retenciones.colocar", {"carro_id": c["id"], "tipo": "cliente", "motivo": "espera instrucciones"})
    r = ver(con, "demo 1001")
    que = [f["Qué pasó"] for f in r["filas"]]
    assert "Movido de vía" in que and "Retenido: Instrucción del cliente" in que
    assert r["filas"] == sorted(r["filas"], key=lambda f: f["Fecha"], reverse=True)
    assert ("Retenciones activas", "Instrucción del cliente") in r["resumen"]
    assert all(set(f) == {"Fecha", "Qué pasó", "Dónde", "Detalle", "Registró"} for f in r["filas"])

def test_incluye_guia_y_tren(con):
    c = carro(con, "1002")                                       # trae guía de demostración
    hechos = linea_de_tiempo(con, c)
    assert any(h["tipo"] == "guia" for h in hechos)
    con.execute("INSERT INTO tren(identificacion,direccion,estado,creado_en) VALUES('T9','salida','en_formación','2030-01-01T00:00:00+00:00')")
    t = con.execute("SELECT id FROM tren WHERE identificacion='T9'").fetchone()["id"]
    con.execute("INSERT INTO tren_carro(tren_id,secuencia,inicial,numero,cargado) VALUES(?,3,?,?,1)", (t, c["inicial"], c["numero"]))
    primero = linea_de_tiempo(con, c)[0]
    assert primero["que"] == "Puesto en el tren de salida T9" and "posición 3" in primero["detalle"]
