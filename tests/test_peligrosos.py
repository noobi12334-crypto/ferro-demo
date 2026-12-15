import pytest

from app import db, peligrosos
from app.main import crear_servidor     # noqa: F401  registra todas las vistas y acciones
from app.nucleo import VISTAS, ReglaError, ejecutar, insertar, ahora

db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}
PATIO = {"nombre": "patio", "rol": "jefe_patio"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def uno(con, sql, *a):
    return con.execute(sql, a).fetchone()

def tren_con(con, *stccs):
    """Tren de salida en formación con un carro cargado por STCC (None = carro sin peligrosos)."""
    tid = insertar(con, "tren", {"identificacion": "TP", "direccion": "salida", "ferrocarril": "SOCD", "estado": "en_formación",
                                 "creado_en": ahora()})
    for i, s in enumerate(stccs, 1):
        insertar(con, "tren_carro", {"tren_id": tid, "secuencia": i, "inicial": "PRUE", "numero": str(100 + i), "cargado": 1,
                                     "stcc": s or "9900001", "guia_numero": None})
    return tid

def test_mercancias_demo_traen_datos_onu(con):
    m = uno(con, "SELECT * FROM mercancia WHERE stcc='4900001'")
    assert (m["onu"], m["clase"], m["grupo_embalaje"], m["gre"]) == ("1203", "3", "II", "128")
    assert uno(con, "SELECT COUNT(*) n FROM mercancia WHERE peligrosa=1 AND onu IS NOT NULL")["n"] == 4

def test_catalogo_exige_datos_onu_a_las_peligrosas(con):
    base = {"stcc": "4900099", "descripcion": "ACIDO (PRUEBA)", "peligrosa": 1}
    with pytest.raises(ReglaError, match="número ONU"):
        ejecutar(con, ADMIN, "catalogos.nuevo_mercancia", base)
    with pytest.raises(ReglaError, match="4 dígitos"):
        ejecutar(con, ADMIN, "catalogos.nuevo_mercancia", {**base, "onu": "12", "nombre_envio": "X", "clase": "8", "gre": "137"})
    ejecutar(con, ADMIN, "catalogos.nuevo_mercancia", {**base, "onu": "UN 1830", "nombre_envio": "ÁCIDO SULFÚRICO", "clase": "8",
                                                       "grupo_embalaje": "II", "gre": "137"})
    assert uno(con, "SELECT onu FROM mercancia WHERE stcc='4900099'")["onu"] == "1830"
    with pytest.raises(ReglaError, match="Peligrosa"):
        ejecutar(con, ADMIN, "catalogos.nuevo_mercancia", {"stcc": "9900098", "descripcion": "X", "onu": "1203"})

def test_incompatibles():
    assert peligrosos.incompatibles("3", "5.1") and peligrosos.incompatibles("5.1", "3")
    assert peligrosos.incompatibles("1", "9")
    assert not peligrosos.incompatibles("3", "3") and not peligrosos.incompatibles("3", "8") and not peligrosos.incompatibles(None, "1")

def test_separacion_al_formar_y_despachar(con):
    tid = tren_con(con, None, "4900001", "4900004")      # gasolina (3) junto a peróxido (5.1)
    malos, avisos = peligrosos.revisar_tren(con, tid)
    assert len(malos) == 1 and "PRUE 102" in malos[0] and "PRUE 103" in malos[0] and not avisos
    with pytest.raises(ReglaError, match="no deben ir juntos"):
        ejecutar(con, PATIO, "trenes.despachar", {"id": tid})
    bien = tren_con(con, "4900001", None, "4900004")     # un carro de cemento en medio, pero gasolina junto a la locomotora
    malos, avisos = peligrosos.revisar_tren(con, bien)
    assert not malos and "posición 1" in avisos[0]

def test_combustibles_juntos_si_pueden_ir(con):
    assert peligrosos.revisar_tren(con, tren_con(con, None, "4900001", "4900002")) == ([], [])

def test_hoja_de_emergencia(con):
    tid = tren_con(con, None, "4900003", None, "4900004")
    r = VISTAS["trenes.emergencia"]["fn"](con, {"tren": tid})
    assert [f["ONU"] for f in r["filas"]] == ["UN1075", "UN2014"]
    assert r["filas"][1]["Guía GRE"] == "140" and r["filas"][1]["Riesgo secundario"] == "8"
    assert ("Separación", "Correcta") in r["resumen"] and ("Emergencias", "911") in r["resumen"]

def test_guia_no_se_emite_si_al_catalogo_le_faltan_datos(con):
    from app.comercial import validar_guia
    con.execute("UPDATE mercancia SET gre=NULL WHERE stcc='4900001'")
    g = dict(uno(con, "SELECT * FROM guia LIMIT 1"), stcc="4900001")
    assert any("guía GRE" in e for e in validar_guia(con, g))

def test_base_anterior_completa_el_combustible_demo(tmp_path):
    c = db.conectar(tmp_path / "vieja.db")
    c.executescript(db.ESQUEMA)
    db.crear_usuario(c, "admin", "admin", "x")
    c.execute("INSERT INTO mercancia(stcc,descripcion,peligrosa) VALUES('4900001','COMBUSTIBLE (DEMO)',1)")
    db.inicializar(c, "x")
    assert uno(c, "SELECT onu, gre FROM mercancia WHERE stcc='4900001'")[:] == ("1203", "128")
    c.close()
