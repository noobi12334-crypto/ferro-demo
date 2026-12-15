import pytest

from app import db
from app.main import Aplicacion       # noqa: F401  registra todas las vistas y acciones
from app.nucleo import VISTAS, ReglaError, ejecutar

db.ITERACIONES = 1000
MESA = {"nombre": "mesa", "rol": "mesa_carros"}
EDI = {"nombre": "edi", "rol": "edi"}
ADMIN = {"nombre": "admin", "rol": "admin"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def un_carro(con, cargado=1):
    return con.execute("SELECT * FROM carro WHERE en_linea=1 AND cargado=? AND capacidad_kg IS NOT NULL AND tara_kg IS NOT NULL ORDER BY id",
                       (cargado,)).fetchone()

def bascula(con):
    return con.execute("SELECT * FROM bascula WHERE codigo='BAS-POX-1'").fetchone()

def test_pesaje_correcto_calcula_neto_y_folio(con):
    c = un_carro(con, 0)
    r = ejecutar(con, MESA, "basculas.pesar", {"carro_id": c["id"], "bascula_id": bascula(con)["id"], "bruto_kg": c["tara_kg"] + 500})
    assert r["folio"] == "BAS-POX-1-00001"
    p = con.execute("SELECT * FROM pesaje").fetchone()
    assert p["neto_kg"] == 500 and p["tara_kg"] == c["tara_kg"] and p["sobrepeso_kg"] == 0 and p["valido"] == 1
    assert con.execute("SELECT 1 FROM movimiento WHERE carro_id=? AND tipo='pesaje'", (c["id"],)).fetchone()

def test_sobrepeso_marca_inspeccion_pero_no_retiene(con):
    c = un_carro(con)
    bruto = c["tara_kg"] + c["capacidad_kg"] + 2000
    r = ejecutar(con, MESA, "basculas.pesar", {"carro_id": c["id"], "bascula_id": bascula(con)["id"], "bruto_kg": bruto})
    assert "Sobrepeso de 2,000 kg" in r["mensaje"] and "inspección pendiente" in r["mensaje"]
    c2 = con.execute("SELECT * FROM carro WHERE id=?", (c["id"],)).fetchone()
    assert c2["inspeccion_pendiente"] == 1 and c2["mal_orden"] == c["mal_orden"]
    assert not con.execute("SELECT 1 FROM retencion WHERE carro_id=? AND liberada_en IS NULL AND motivo LIKE '%obrepeso%'", (c["id"],)).fetchone()
    fila = VISTAS["basculas.pesajes"]["fn"](con, {"resultado": "sobrepeso"})["filas"][0]
    assert fila["Resultado"] == "SOBREPESO"

def test_calibracion_vencida_no_valida_para_cobro(con):
    b = bascula(con)
    con.execute("UPDATE bascula SET proxima_calibracion='2000-01-01' WHERE id=?", (b["id"],))
    c = un_carro(con, 0)
    r = ejecutar(con, MESA, "basculas.pesar", {"carro_id": c["id"], "bascula_id": b["id"], "bruto_kg": c["tara_kg"] + 10})
    assert "NO válido para cobro" in r["mensaje"]
    assert VISTAS["basculas.basculas"]["fn"](con, {})[0]["Estado"] == "VENCIDA"

def test_validaciones_y_permisos(con):
    c, b = un_carro(con, 0), bascula(con)
    with pytest.raises(ReglaError, match="tara no puede ser mayor"):
        ejecutar(con, MESA, "basculas.pesar", {"carro_id": c["id"], "bascula_id": b["id"], "bruto_kg": 100, "tara_kg": 200})
    with pytest.raises(ReglaError, match="capacidad de la báscula"):
        ejecutar(con, MESA, "basculas.pesar", {"carro_id": c["id"], "bascula_id": b["id"], "bruto_kg": 999999})
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, EDI, "basculas.pesar", {"carro_id": c["id"], "bascula_id": b["id"], "bruto_kg": c["tara_kg"] + 10})
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, MESA, "basculas.calibrar", {"bascula_id": b["id"], "fecha": "2026-01-01", "proxima": "2027-01-01", "certificado": "X"})

def test_alta_y_calibracion(con):
    est = con.execute("SELECT id FROM estacion ORDER BY id").fetchone()["id"]
    ejecutar(con, ADMIN, "basculas.nueva", {"codigo": "bas-cun-1", "nombre": "Cancún", "estacion_id": est, "capacidad_kg": 120000})
    with pytest.raises(ReglaError, match="Ya existe"):
        ejecutar(con, ADMIN, "basculas.nueva", {"codigo": "BAS-CUN-1", "nombre": "Otra", "estacion_id": est, "capacidad_kg": 1})
    bid = con.execute("SELECT id FROM bascula WHERE codigo='BAS-CUN-1'").fetchone()["id"]
    with pytest.raises(ReglaError, match="posterior"):
        ejecutar(con, ADMIN, "basculas.calibrar", {"bascula_id": bid, "fecha": "2026-01-01", "proxima": "2025-01-01", "certificado": "X"})
    ejecutar(con, ADMIN, "basculas.calibrar", {"bascula_id": bid, "fecha": "2026-01-01", "proxima": "2099-01-01", "certificado": "UV-123"})
    assert con.execute("SELECT certificado FROM bascula WHERE id=?", (bid,)).fetchone()[0] == "UV-123"

def test_pendientes_de_pesaje(con):
    antes = len(VISTAS["basculas.pendientes"]["fn"](con, {})["filas"])
    c = un_carro(con)
    ejecutar(con, MESA, "basculas.pesar", {"carro_id": c["id"], "bascula_id": bascula(con)["id"], "bruto_kg": c["tara_kg"] + 1000})
    assert len(VISTAS["basculas.pendientes"]["fn"](con, {})["filas"]) == antes - 1
