import json

import pytest

from app import db, documentos, locomotoras
from app.main import Aplicacion       # noqa: F401  registra todo
from app.nucleo import VISTAS, ReglaError, ejecutar
from app.patio import detalle_tren, patio_grafico

db.ITERACIONES = 1000
MESA = {"nombre": "mesa", "rol": "mesa_carros"}
ADMIN = {"nombre": "admin", "rol": "admin"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def loco(con, numero):
    return con.execute("SELECT * FROM locomotora WHERE numero=?", (numero,)).fetchone()

def tren_en_pox(con, n=3):
    pox = con.execute("SELECT id FROM estacion WHERE codigo='POX'").fetchone()["id"]
    aptos = [c["id"] for v in patio_grafico(con, pox)["vias"] for c in v["carros"] if not c["no_sale"]][:n]
    ferro = con.execute("SELECT scac FROM ferrocarril ORDER BY scac").fetchone()[0]
    return ejecutar(con, MESA, "trenes.armar", {"identificacion": "L-1", "ferrocarril": ferro, "carros": json.dumps(aptos)})["tren"]

def test_demo_trae_locomotoras_ficticias(con):
    filas = VISTAS["trenes.locomotoras"]["fn"](con, {})["filas"]
    assert len(filas) == 3 and all("DEMO" in f["Modelo"] for f in filas)

def test_asignar_calcula_totales_y_reglas(con):
    t = tren_en_pox(con)
    sin = locomotoras.totales(con, t)
    assert sin["locomotoras"] == 0 and "no tiene locomotora" in sin["avisos"][0]
    r = ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t, "locomotora_id": loco(con, "2001")["id"], "papel": "lider"})
    assert "1 locomotora" in r["mensaje"]
    tot = locomotoras.totales(con, t)
    assert tot["locomotoras"] == 1 and tot["hp"] == 4400
    assert tot["longitud_m"] == pytest.approx(sin["longitud_m"] + 22.3)
    assert tot["toneladas_brutas"] == pytest.approx(sin["toneladas_brutas"] + 190, abs=0.11)
    assert tot["hp_por_t"] == round(4400 / tot["toneladas_brutas"], 2)
    with pytest.raises(ReglaError, match="ya tiene locomotora líder"):
        ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t, "locomotora_id": loco(con, "2002")["id"], "papel": "lider"})
    with pytest.raises(ReglaError, match="está en CUN"):
        ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t, "locomotora_id": loco(con, "2003")["id"], "papel": "auxiliar"})
    # la misma locomotora no puede ir en dos trenes activos
    t2 = con.execute("""INSERT INTO tren(identificacion, direccion, ferrocarril, estado, creado_en)
                        VALUES ('L-2', 'entrada', 'SOCD', 'anticipado', '2026-01-01') RETURNING id""").fetchone()[0]
    with pytest.raises(ReglaError, match="ya va en el tren"):
        ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t2, "locomotora_id": loco(con, "2001")["id"], "papel": "lider"})

def test_taller_y_despacho(con):
    t = tren_en_pox(con)
    l = loco(con, "2001")
    ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t, "locomotora_id": l["id"], "papel": "lider"})
    with pytest.raises(ReglaError, match="quítala primero"):
        ejecutar(con, ADMIN, "trenes.locomotora_estado", {"id": l["id"], "estado": "taller"})
    ejecutar(con, MESA, "trenes.quitar_locomotora", {"id": t, "locomotora_id": l["id"]})
    ejecutar(con, ADMIN, "trenes.locomotora_estado", {"id": l["id"], "estado": "taller", "nota": "revisión de frenos"})
    with pytest.raises(ReglaError, match="no está en servicio"):
        ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t, "locomotora_id": l["id"], "papel": "lider"})
    l2 = loco(con, "2002")
    ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t, "locomotora_id": l2["id"], "papel": "lider"})
    ejecutar(con, ADMIN, "trenes.despachar", {"id": t})
    assert loco(con, "2002")["estacion_id"] is None and "Salió con el tren" in loco(con, "2002")["nota"]
    assert locomotoras.tren_actual(con, l2["id"]) is None                 # el tren ya no está activo
    assert locomotoras.totales(con, t)["locomotoras"] == 1                 # pero el registro se conserva
    with pytest.raises(ReglaError, match="ya no está activo"):
        ejecutar(con, MESA, "trenes.quitar_locomotora", {"id": t, "locomotora_id": l2["id"]})

def test_alta_validaciones_y_permisos(con):
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, MESA, "trenes.locomotora_alta", {"inicial": "FDEM", "numero": "9"})
    with pytest.raises(ReglaError, match="ya existe"):
        ejecutar(con, ADMIN, "trenes.locomotora_alta", {"inicial": "fdem", "numero": "2001"})
    with pytest.raises(ReglaError, match="Revisa la peso"):
        ejecutar(con, ADMIN, "trenes.locomotora_alta", {"inicial": "FDEM", "numero": "9", "peso_kg": 900})
    ejecutar(con, ADMIN, "trenes.locomotora_alta", {"inicial": "FDEM", "numero": "9"})
    t = tren_en_pox(con)
    ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t, "locomotora_id": loco(con, "9")["id"], "papel": "lider"})
    tot = locomotoras.totales(con, t)
    assert tot["parcial"] and any("locomotoras sin peso" in x for x in tot["faltan"])

def test_limites_configurables_y_vistas(con):
    t = tren_en_pox(con)
    ejecutar(con, MESA, "trenes.asignar_locomotora", {"id": t, "locomotora_id": loco(con, "2001")["id"], "papel": "lider"})
    assert not any("límite" in a for a in locomotoras.totales(con, t)["avisos"])      # sin parámetro no se revisa
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, MESA, "trenes.limites_tren", {"longitud_max_m": 30})
    ejecutar(con, ADMIN, "trenes.limites_tren", {"longitud_max_m": 30})
    assert any("longitud" in a and "límite" in a for a in locomotoras.totales(con, t)["avisos"])
    comp = VISTAS["trenes.composicion"]["fn"](con, {"tren": t})
    assert comp["filas"][0]["Sec."] == "L1" and comp["filas"][0]["AAR"] == "Locomotora"
    assert dict(comp["resumen"])["Locomotoras"] == 1 and "límite" in comp["aviso"]
    fila = next(f for f in VISTAS["trenes.trenes"]["fn"](con, {}) if f["#"] == t)
    assert fila["Locomotoras"] == "FDEM 2001"
    assert detalle_tren(con, t)["totales"]["hp"] == 4400
    doc = documentos.detalle(con, ejecutar(con, MESA, "documentos.nuevo", {"plantilla": "CONSIST", "referencia": str(t)})["documento"])
    assert doc["datos"]["locomotoras"][0][1] == "FDEM 2001" and float(doc["datos"]["longitud"]) > 22

def test_limites_se_quitan_al_dejarlos_vacios(con):
    ejecutar(con, ADMIN, "trenes.limites_tren", {"longitud_max_m": 900, "toneladas_max": 5000})
    assert con.execute("SELECT valor FROM parametro WHERE clave='tren_toneladas_max'").fetchone()[0] == "5000.0"
    ejecutar(con, ADMIN, "trenes.limites_tren", {})
    assert not con.execute("SELECT 1 FROM parametro WHERE clave LIKE 'tren_%_max%'").fetchone()
