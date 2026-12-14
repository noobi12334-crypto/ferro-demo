import sqlite3
from datetime import datetime, timedelta

import pytest

from app import alertas, db, respaldos
from app.main import crear_servidor     # noqa: F401  registra todas las vistas y acciones
from app.nucleo import ReglaError, cadena_integra, ejecutar

db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}
PATIO = {"nombre": "patio", "rol": "jefe_patio"}
MESA = {"nombre": "mesa", "rol": "mesa_carros"}
CONSULTA = {"nombre": "consulta", "rol": "consulta"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def base(con):
    return respaldos.ruta_base(con)

# ------------------------------------------------------------- respaldos
def test_respaldar_crea_copia_valida(con):
    r = ejecutar(con, ADMIN, "utilerias.respaldar", {})
    copias = respaldos.listar(base(con))
    assert len(copias) == 1 and copias[0]["tipo"] == "manual" and copias[0]["archivo"] in r["mensaje"]
    respaldos.validar(copias[0]["ruta"])
    assert con.execute("SELECT accion FROM bitacora ORDER BY id DESC LIMIT 1").fetchone()[0] == "utilerias.respaldar"

def test_solo_admin_respalda(con):
    for u in (PATIO, MESA, CONSULTA):
        with pytest.raises(ReglaError) as e:
            ejecutar(con, u, "utilerias.respaldar", {})
        assert e.value.codigo == 403

def test_restaurar_devuelve_los_datos_y_guarda_los_previos(con):
    antes = con.execute("SELECT COUNT(*) FROM carro").fetchone()[0]
    ejecutar(con, ADMIN, "utilerias.respaldar", {})
    copia = respaldos.listar(base(con))[0]["archivo"]
    con.execute("DELETE FROM pedido_carro"); con.execute("DELETE FROM carro WHERE id NOT IN (SELECT carro_id FROM movimiento) "
                                                        "AND id NOT IN (SELECT carro_id FROM retencion WHERE carro_id IS NOT NULL) "
                                                        "AND id NOT IN (SELECT carro_id FROM unidad WHERE carro_id IS NOT NULL)")
    assert con.execute("SELECT COUNT(*) FROM carro").fetchone()[0] < antes
    with pytest.raises(ReglaError):            # sin confirmar no hace nada
        ejecutar(con, ADMIN, "utilerias.restaurar", {"archivo": copia, "motivo": "prueba"})
    ejecutar(con, ADMIN, "utilerias.restaurar", {"archivo": copia, "confirmo": 1, "motivo": "prueba"})
    assert con.execute("SELECT COUNT(*) FROM carro").fetchone()[0] == antes
    assert any(r["tipo"] == "antes" for r in respaldos.listar(base(con)))
    assert cadena_integra(con)

def test_restaurar_rechaza_nombres_ajenos(con):
    for archivo in ("../t.db", "/etc/passwd", "ferro-20260101-000000-manual.db"):
        with pytest.raises(ReglaError):
            ejecutar(con, ADMIN, "utilerias.restaurar", {"archivo": archivo, "confirmo": 1, "motivo": "x"})

def test_validar_rechaza_archivo_que_no_es_base(tmp_path):
    malo = tmp_path / "malo.db"
    malo.write_bytes(b"esto no es sqlite" * 100)
    with pytest.raises(ReglaError):
        respaldos.validar(malo)
    otra = tmp_path / "otra.db"
    sqlite3.connect(otra).execute("CREATE TABLE x(a)").connection.close()
    with pytest.raises(ReglaError):
        respaldos.validar(otra)

def test_respaldo_diario_solo_una_vez_y_depura(con, monkeypatch):
    b = base(con)
    assert respaldos.respaldo_diario(b) is not None
    assert respaldos.respaldo_diario(b) is None          # ya hay una de hoy
    monkeypatch.setattr(respaldos, "CONSERVAR", 3)
    d = respaldos.carpeta(b)
    for i in range(5):                                   # copias viejas falsas
        (d / f"ferro-2020010{i + 1}-000000-auto.db").write_bytes(b"")
    respaldos.depurar(b)
    assert len(respaldos.listar(b)) == 3
    assert respaldos.listar(b)[0]["fecha"].year > 2020    # se conserva la más nueva

# ------------------------------------------------------------- alertas
def textos(con, u):
    return " | ".join(a["texto"] for a in alertas.alertas(con, u))

def test_alertas_por_puesto(con):
    # datos demo: una habilitación vencida, una por vencer y carros colocados hace 5 días con 2 libres
    t = textos(con, PATIO)
    assert "vencida" in t and "vence" in t and "demora" in t
    assert "respaldo" not in t                           # solo el administrador ve lo de respaldos
    assert "respaldo" in textos(con, ADMIN)
    assert "habilitación" not in textos(con, CONSULTA)   # datos de personas: solo supervisión

def test_alerta_de_respaldo_desaparece_al_respaldar(con):
    assert "ningún respaldo" in textos(con, ADMIN)
    respaldos.respaldar(base(con))
    assert "respaldo" not in textos(con, ADMIN)

def test_alertas_de_retencion_y_programado_viejos(con):
    viejo = (datetime.now().astimezone() - timedelta(days=5)).isoformat(timespec="seconds")
    carro = con.execute("SELECT id, via_id FROM carro LIMIT 1").fetchone()
    con.execute("INSERT INTO retencion(tipo,carro_id,motivo,creada_en) VALUES('aduana',?,'prueba',?)", (carro["id"], viejo))
    con.execute("""INSERT INTO movimiento(carro_id,tipo,origen_id,destino_id,estado,fecha_evento,creado_por,creado_en)
                   VALUES(?,'traslado',?,?,'programado',?,'mesa',?)""", (carro["id"], carro["via_id"], carro["via_id"], viejo, viejo))
    t = textos(con, MESA)
    assert "retención" in t and "sin confirmar" in t
    assert "sin confirmar" not in textos(con, CONSULTA)

def test_alertas_ordenadas_y_navegables(con):
    a = alertas.alertas(con, ADMIN)
    niveles = [x["nivel"] for x in a]
    assert niveles == sorted(niveles, key=lambda n: n != "alta")
    from app.nucleo import VISTAS
    assert all(x["ir"]["vista"] in VISTAS for x in a)
