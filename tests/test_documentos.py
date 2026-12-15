import json

import pytest

from app import db, documentos
from app.main import Aplicacion       # noqa: F401  registra todas las vistas y acciones
from app.nucleo import VISTAS, ReglaError, ejecutar, filas
from app.patio import patio_grafico

db.ITERACIONES = 1000
MESA = {"nombre": "mesa", "rol": "mesa_carros"}
JEFE = {"nombre": "jefe", "rol": "jefe_patio"}
ADMIN = {"nombre": "admin", "rol": "admin"}
CONSULTA = {"nombre": "visita", "rol": "consulta"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def nuevo(con, plantilla, ref="", u=MESA):
    return ejecutar(con, u, "documentos.nuevo", {"plantilla": plantilla, "referencia": ref})["documento"]

def tren(con):
    aptos = [c["id"] for v in patio_grafico(con)["vias"] for c in v["carros"] if not c["no_sale"]][:3]
    ferro = con.execute("SELECT scac FROM ferrocarril ORDER BY scac").fetchone()[0]
    return ejecutar(con, MESA, "trenes.armar", {"identificacion": "DOC-1", "ferrocarril": ferro, "carros": json.dumps(aptos)})["tren"]

def test_consist_se_autollena_con_folio(con):
    t = tren(con)
    did = nuevo(con, "CONSIST", f"#{t}")
    d = documentos.detalle(con, did)
    assert d["folio"].startswith("CONSIST-") and d["folio"].endswith("-00001")
    assert d["estado"] == "borrador" and d["datos"]["total"] == "3" and len(d["datos"]["carros"]) == 3
    assert d["datos"]["carros"][0][0] == "1"
    assert "Sin validez oficial" in d["leyenda"]
    assert documentos.detalle(con, nuevo(con, "CONSIST"))["folio"].endswith("-00002")

def test_ciclo_borrador_emitido_firmas_reabrir_cancelar(con):
    did = nuevo(con, "SOL_VACIO")
    with pytest.raises(ReglaError, match="vacío"):
        ejecutar(con, MESA, "documentos.emitir", {"id": did})
    datos = documentos.detalle(con, did)["datos"] | {"cliente": "CEMENTOS DEMO", "cantidad": "4", "fecha_requerida": "2026-12-20"}
    ejecutar(con, MESA, "documentos.guardar", {"id": did, "datos": json.dumps(datos)})
    ejecutar(con, MESA, "documentos.emitir", {"id": did})
    with pytest.raises(ReglaError, match="Solo un borrador"):
        ejecutar(con, MESA, "documentos.guardar", {"id": did, "datos": json.dumps(datos | {"cantidad": "5"})})
    ejecutar(con, MESA, "documentos.firmar", {"id": did})
    ejecutar(con, JEFE, "documentos.firmar", {"id": did, "nota": "revisado"})
    with pytest.raises(ReglaError, match="Ya firmaste"):
        ejecutar(con, MESA, "documentos.firmar", {"id": did})
    ejecutar(con, JEFE, "documentos.reabrir", {"id": did, "motivo": "cantidad equivocada"})
    ejecutar(con, MESA, "documentos.guardar", {"id": did, "datos": json.dumps(datos | {"cantidad": "5"}), "motivo": "corrige cantidad"})
    ejecutar(con, MESA, "documentos.cancelar", {"id": did, "motivo": "el cliente ya no lo necesita"})
    d = documentos.detalle(con, did)
    assert d["estado"] == "cancelado" and d["datos"]["cantidad"] == "5"
    assert [v["version"] for v in d["versiones"]] == [6, 5, 4, 3, 2, 1]
    assert len(d["firmas"]) == 2 and all(f["version"] == 3 for f in d["firmas"])
    with pytest.raises(ReglaError, match="ya está cancelado"):
        ejecutar(con, MESA, "documentos.cancelar", {"id": did, "motivo": "x"})

def test_validacion_de_datos(con):
    did = nuevo(con, "SOL_VACIO")
    base = documentos.detalle(con, did)["datos"]
    for malo, error in [({"cantidad": "muchos"}, "número"), ({"fecha_requerida": "20/12/2026"}, "Fecha no válida"),
                        ({"cliente": "x" * 400}, "Demasiado largo")]:
        with pytest.raises(ReglaError, match=error):
            ejecutar(con, MESA, "documentos.guardar", {"id": did, "datos": json.dumps(base | malo)})
    with pytest.raises(ReglaError, match="dañados"):
        ejecutar(con, MESA, "documentos.guardar", {"id": did, "datos": "{roto"})
    # campos desconocidos se ignoran y los renglones vacíos de una tabla se quitan
    od = nuevo(con, "OD14")
    datos = documentos.detalle(con, od)["datos"] | {"extra": "no", "trabajos": [["1", "DEMO 1001", "R1", "C1", "traslado", "", ""], [""] * 7]}
    ejecutar(con, MESA, "documentos.guardar", {"id": od, "datos": json.dumps(datos)})
    d = documentos.detalle(con, od)["datos"]
    assert "extra" not in d and len(d["trabajos"]) == 1
    with pytest.raises(ReglaError, match="renglón"):
        ejecutar(con, MESA, "documentos.guardar", {"id": od, "datos": json.dumps(d | {"trabajos": [["solo una columna"]]})})

def test_autollenado_desde_estacion_ticket_e_inspeccion(con):
    est = con.execute("SELECT codigo FROM estacion ORDER BY id").fetchone()[0]
    inv = documentos.detalle(con, nuevo(con, "INVENTARIO", est))["datos"]
    assert int(inv["total"]) == len(inv["carros"]) > 0
    cierre = documentos.detalle(con, nuevo(con, "TURNO_CIERRE", est))["datos"]
    assert cierre["resumen"][0][0] == "Carros en línea"
    c = con.execute("SELECT * FROM carro WHERE en_linea=1 AND tara_kg IS NOT NULL ORDER BY id").fetchone()
    b = con.execute("SELECT id FROM bascula").fetchone()[0]
    folio = ejecutar(con, MESA, "basculas.pesar", {"carro_id": c["id"], "bascula_id": b, "bruto_kg": c["tara_kg"] + 100})["folio"]
    assert documentos.detalle(con, nuevo(con, "TICKET", folio))["datos"]["neto"] == "100"
    with pytest.raises(ReglaError, match="no se llena solo"):
        nuevo(con, "SOL_SERVICIO", "algo")
    with pytest.raises(ReglaError, match="No existe ese tren"):
        nuevo(con, "CONSIST", "9999")

def test_plantilla_institucional_con_version(con):
    texto = "Estación | texto\nFecha | fecha\nTrabajos | tabla: Equipo, Vía, Trabajo\nObservaciones | area"
    ejecutar(con, ADMIN, "documentos.importar_plantilla", {"codigo": "od14", "nombre": "OD-14 institucional", "campos": texto})
    viejo = nuevo(con, "OD14")
    ejecutar(con, ADMIN, "documentos.importar_plantilla", {"codigo": "OD14", "nombre": "OD-14 institucional", "campos": texto + "\nTurno | texto"})
    p = documentos.plantillas(con)["OD14"]
    assert p["origen"] == "institucional" and p["version"] == 2 and len(p["campos"]) == 5
    assert len(documentos.detalle(con, viejo)["campos"]) == 4          # el documento conserva su estructura
    with pytest.raises(ReglaError, match="tabla necesita"):
        ejecutar(con, ADMIN, "documentos.importar_plantilla", {"codigo": "X", "nombre": "X", "campos": "Algo | tabla"})
    with pytest.raises(ReglaError, match="permiso"):
        ejecutar(con, MESA, "documentos.importar_plantilla", {"codigo": "X", "nombre": "X", "campos": "A | texto"})

def test_permisos_y_lista(con):
    with pytest.raises(ReglaError, match="permiso"):
        nuevo(con, "SOL_VACIO", u=CONSULTA)
    nuevo(con, "SOL_VACIO"); nuevo(con, "INCIDENCIA")
    r = VISTAS["documentos.documentos"]["fn"](con, {"estado": "borrador"})
    assert len(r["filas"]) == 2 and VISTAS["documentos.documentos"]["permiso"] == "documentos"
    assert len(filas(con, "SELECT * FROM documento_version")) == 2
