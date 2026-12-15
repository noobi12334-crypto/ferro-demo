import shutil
from pathlib import Path

import pytest

from app import db
from app.main import crear_servidor     # noqa: F401  registra todas las vistas y acciones
from app.nucleo import VISTAS, ReglaError, ejecutar

db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}
MESA = {"nombre": "mesa", "rol": "mesa_carros"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def uno(con, sql, *a):
    return con.execute(sql, a).fetchone()

def test_datos_de_inicio_son_la_red_de_tren_maya(con):
    assert uno(con, "SELECT COUNT(*) n FROM tramo")["n"] == 9
    assert [r["codigo"] for r in con.execute("SELECT codigo FROM estacion ORDER BY id")] == ["POX", "PRG", "CUN", "PAL", "CTM"]
    pox = uno(con, "SELECT e.*, t.codigo tramo FROM estacion e JOIN tramo t ON t.id=e.tramo_id WHERE e.codigo='POX'")
    assert pox["tipo"] == "terminal_intermodal" and pox["tramo"] == "T3" and pox["municipio"] == "Umán"
    assert uno(con, "SELECT intercambio FROM estacion WHERE codigo='PAL'")["intercambio"] == 1
    assert uno(con, "SELECT km_fin FROM tramo WHERE codigo='RPP'")["km_fin"] == 48.7
    assert uno(con, "SELECT COUNT(*) n FROM via v JOIN estacion e ON e.id=v.estacion_id WHERE e.codigo='PRG' AND v.tipo='combustible'")["n"] == 1
    assert "prototipo" in uno(con, "SELECT valor FROM parametro WHERE clave='ferrocarril_nombre'")["valor"]

def test_cargar_red_no_duplica_ni_pisa(con):
    con.execute("UPDATE estacion SET nombre='MI TERMINAL CANCUN', tipo='patio' WHERE codigo='CUN'")
    r = ejecutar(con, ADMIN, "catalogos.tramo__red_tren_maya", {})
    assert "0 registros" in r["mensaje"] and "PRG" in r["mensaje"]
    assert uno(con, "SELECT COUNT(*) n FROM tramo")["n"] == 9
    assert uno(con, "SELECT nombre, tipo FROM estacion WHERE codigo='CUN'")[:] == ("MI TERMINAL CANCUN", "patio")

def test_cargar_red_en_una_base_sin_ella(tmp_path):
    """Una base con otras estaciones recibe los tramos y las 5 terminales."""
    c = db.conectar(tmp_path / "otra.db")
    c.executescript(db.ESQUEMA)
    db.crear_usuario(c, "admin", "admin", "x")
    c.execute("INSERT INTO estacion(codigo,nombre,intercambio) VALUES('ENL','ENLACE VIEJO',1)")
    db.inicializar(c, "x")
    assert "14 registros" in ejecutar(c, ADMIN, "catalogos.tramo__red_tren_maya", {})["mensaje"]
    c.close()

def test_solo_admin_carga_la_red(con):
    with pytest.raises(ReglaError) as e:
        ejecutar(con, MESA, "catalogos.tramo__red_tren_maya", {})
    assert e.value.codigo == 403

def test_alta_de_terminal_con_tramo_y_kilometro(con):
    ejecutar(con, ADMIN, "catalogos.nuevo_tramo", {"codigo": "x1", "nombre": "Tramo de prueba", "km_inicio": 0, "km_fin": 120, "carga": 1})
    t = uno(con, "SELECT id FROM tramo WHERE codigo='X1'")["id"]
    ejecutar(con, ADMIN, "catalogos.nuevo_estacion", {"codigo": "ter", "nombre": "Terminal prueba", "tipo": "terminal_combustibles",
                                                      "tramo_id": t, "km": 35.5, "especialidad": "Diésel y turbosina", "activa": 1})
    fila = next(f for f in VISTAS["catalogos.estacion"]["fn"](con, {}) if f["Código"] == "TER")
    assert fila["Tramo"] == "X1" and fila["Tipo"] == "Terminal de combustibles" and fila["Kilómetro (cadenamiento)"] == 35.5
    with pytest.raises(ReglaError, match="kilómetro final"):
        ejecutar(con, ADMIN, "catalogos.nuevo_tramo", {"codigo": "X2", "nombre": "Al revés", "km_inicio": 50, "km_fin": 10})
    with pytest.raises(ReglaError, match="Opción no válida"):
        ejecutar(con, ADMIN, "catalogos.nuevo_estacion", {"codigo": "ZZ", "nombre": "Mal tipo", "tipo": "nave_espacial"})

def test_cliente_rfc_sector_y_correo(con):
    ejecutar(con, ADMIN, "catalogos.nuevo_cliente", {"codigo": "HOT", "nombre": "HOTELERA DEMO", "rfc": "hde-010203-ab1",
                                                     "sector": "turismo", "correo": "compras@hotelera.demo"})
    r = uno(con, "SELECT rfc, sector FROM cliente WHERE codigo='HOT'")
    assert r["rfc"] == "HDE010203AB1" and r["sector"] == "turismo"
    fila = next(f for f in VISTAS["catalogos.cliente"]["fn"](con, {}) if f["Código"] == "HOT")
    assert fila["Sector"] == "Hotelería, restaurantes y turismo"
    for malo in ({"rfc": "123"}, {"correo": "sin-arroba"}, {"sector": "piratería"}):
        with pytest.raises(ReglaError):
            ejecutar(con, ADMIN, "catalogos.nuevo_cliente", {"codigo": "MAL", "nombre": "MAL", **malo})

def test_importar_estaciones_con_tramo_por_codigo(con):
    ejecutar(con, ADMIN, "catalogos.tramo__red_tren_maya", {})
    csv = "codigo;nombre;tipo;tramo;km\nVAL;Valladolid;estacion;T4;120\nSIN;Sin tipo;;;"
    assert "2 nuevos" in ejecutar(con, ADMIN, "catalogos.importar_estacion", {"mensaje": csv})["mensaje"]
    assert uno(con, "SELECT t.codigo FROM estacion e JOIN tramo t ON t.id=e.tramo_id WHERE e.codigo='VAL'")["codigo"] == "T4"
    assert uno(con, "SELECT tipo FROM estacion WHERE codigo='SIN'")["tipo"] == "estacion"
    with pytest.raises(ReglaError, match="no existe tramo"):
        ejecutar(con, ADMIN, "catalogos.importar_estacion", {"mensaje": "codigo;nombre;tramo\nQQQ;Q;T99"})

def test_base_anterior_se_actualiza_sin_perder_datos(tmp_path):
    original = Path(__file__).resolve().parent.parent / "ferro2.db"
    if not original.exists():
        pytest.skip("no hay base de la carpeta para probar")
    copia = tmp_path / "vieja.db"
    shutil.copy(original, copia)
    c = db.conectar(copia)
    antes = c.execute("SELECT COUNT(*) FROM carro").fetchone()[0]
    db.inicializar(c, "x")
    db.inicializar(c, "x")                       # dos veces no falla
    assert c.execute("SELECT COUNT(*) FROM carro").fetchone()[0] == antes
    assert {"tipo", "tramo_id", "km"} <= {r["name"] for r in c.execute("PRAGMA table_info(estacion)")}
    assert {"rfc", "sector"} <= {r["name"] for r in c.execute("PRAGMA table_info(cliente)")}
    c.close()

def test_base_sin_red_marca_sus_intercambios(tmp_path):
    """Simula una base de antes de esta versión: sin tramos ni columnas nuevas."""
    c = db.conectar(tmp_path / "vieja.db")
    c.executescript(db.ESQUEMA)
    db.crear_usuario(c, "admin", "admin", "x")
    c.execute("INSERT INTO estacion(codigo,nombre,intercambio) VALUES('ENL','ENLACE',1), ('NTE','NORTE',0)")
    db.inicializar(c, "x")
    assert uno(c, "SELECT tipo FROM estacion WHERE codigo='ENL'")["tipo"] == "conexion"
    assert uno(c, "SELECT tipo FROM estacion WHERE codigo='NTE'")["tipo"] == "estacion"
    c.close()
