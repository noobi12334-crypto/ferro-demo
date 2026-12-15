import pytest

from app import db, edi, edi_lectura
from app.nucleo import VISTAS, ReglaError, ejecutar
from tests.test_sistema import ADMIN, MESA, mensaje_418, uno, via

OPERADOR = {"nombre": "operador", "rol": "edi"}
OTRO = {"nombre": "otro", "rol": "edi"}

@pytest.fixture
def con(tmp_path):
    db.ITERACIONES = 1000
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    yield c
    c.close()

def saliente(con, u=OPERADOR):
    ejecutar(con, MESA, "trenes.formar", {"identificacion": "T1", "ferrocarril": "SOCD", "via_id": via(con, "R2")})
    return ejecutar(con, u, "edi.generar_418", {"id": uno(con, "SELECT id FROM tren")["id"]})["ir"]

def test_trozos_reconstruyen_el_original_exacto():
    for texto in (mensaje_418(), "﻿ \n" + mensaje_418() + "\n\n", mensaje_418().replace("~\n", "~")):
        partes = edi_lectura.trozos(texto)
        assert "".join(t for t, _ in partes) == texto
        assert [n for _, n in partes if n] == list(range(1, len(edi.separar(texto)) + 1))

def test_detalle_interpreta_segmentos_y_oculta_seguridad(con):
    texto = mensaje_418()
    isa = texto.split("*")
    isa[4] = "CLAVE12345"                        # ISA04, información de seguridad
    texto = "*".join(isa)
    mid = ejecutar(con, ADMIN, "edi.recibir", {"mensaje": texto})["ir"]
    d = edi.detalle(con, mid)
    assert d["original"] == texto                      # el original se guarda tal cual
    seg = {s["tag"]: s for s in d["segmentos"]}
    assert seg["ISA"]["nombre"] == "Encabezado del intercambio"
    assert all("CLAVE" not in e["valor"] for e in seg["ISA"]["elementos"])
    st = next(e for e in seg["ST"]["elementos"] if e["ref"] == "ST01")
    assert st["significado"] == "Consist anticipado de intercambio"
    w2 = next(s for s in d["segmentos"] if s["tag"] == "W2")
    assert any(e["nombre"] == "Inicial" for e in w2["elementos"])
    assert "418" in d["resumen"] and d["operativo"] == "pendiente_conciliacion"

def test_flujo_saliente_autorizar_enviar_acuse_y_conciliar(con):
    mid = saliente(con)
    assert edi.detalle(con, mid)["estado_texto"] == "Pendiente de autorización"
    with pytest.raises(ReglaError, match="autorizado puede"):
        ejecutar(con, OPERADOR, "edi.marcar_enviado", {"id": mid, "canal": "VAN 1"})
    with pytest.raises(ReglaError, match="persona distinta"):
        ejecutar(con, OPERADOR, "edi.autorizar", {"id": mid})
    with pytest.raises(ReglaError, match="no se concilia lo que no se ha transmitido"):
        ejecutar(con, OTRO, "edi.conciliar", {"id": mid, "resultado": "conciliado"})
    ejecutar(con, OTRO, "edi.autorizar", {"id": mid, "nota": "revisado contra el tren"})
    ejecutar(con, OPERADOR, "edi.marcar_enviado", {"id": mid, "canal": "VAN folio 9"})
    a = edi.analizar(uno(con, "SELECT original FROM mensaje_edi WHERE id=?", mid)["original"])
    a["errores"] = []
    r = ejecutar(con, OPERADOR, "edi.recibir", {"mensaje": edi.generar_997(a, 7777)})
    assert "no confirma que la operación ocurrió físicamente" in r["mensaje"]
    d = edi.detalle(con, mid)
    assert d["estado_texto"] == "Acuse recibido: aceptado" and d["operativo"] == "pendiente_conciliacion"   # el 997 no concilia
    with pytest.raises(ReglaError, match="Describe"):
        ejecutar(con, OPERADOR, "edi.conciliar", {"id": mid, "resultado": "con_discrepancias"})
    ejecutar(con, OPERADOR, "edi.conciliar", {"id": mid, "resultado": "conciliado", "nota": "entregado en Poxilá"})
    d = edi.detalle(con, mid)
    assert d["operativo"] == "conciliado" and [p["paso"].split(" ")[0] for p in d["flujo"]] == ["Generado", "Autorizado", "Enviado", "Conciliado:"]
    with pytest.raises(ReglaError, match="no tiene conciliación"):
        ejecutar(con, OPERADOR, "edi.conciliar", {"id": mid, "resultado": "conciliado"})

def test_correccion_no_toca_el_original(con):
    mid = saliente(con)
    original = uno(con, "SELECT original FROM mensaje_edi WHERE id=?", mid)["original"]
    with pytest.raises(ReglaError, match="igual al original"):
        ejecutar(con, OPERADOR, "edi.corregir", {"id": mid, "mensaje": original, "motivo": "x"})
    corregido = original.replace("W1*CUT", "W1*CUT2")
    nuevo = ejecutar(con, OPERADOR, "edi.corregir", {"id": mid, "mensaje": corregido, "motivo": "bloque"})["ir"]
    viejo = uno(con, "SELECT * FROM mensaje_edi WHERE id=?", mid)
    assert viejo["original"] == original and viejo["estado"] == "reemplazado"
    n = uno(con, "SELECT * FROM mensaje_edi WHERE id=?", nuevo)
    assert n["deriva_de"] == mid and n["estado"] == "pendiente_autorizacion" and n["original"] == corregido.strip()
    c = edi.comparar_mensajes(con, mid, nuevo)
    cambio = next(x for x in c["diferencias"] if x["op"] == "cambiado")
    assert cambio["elementos"] == [{"ref": "W101", "nombre": "Identificación del bloque", "a": "CUT", "b": "CUT2"}]
    assert c["cambios"] == 1 and not c["equipos_solo_a"]
    assert any(x["id"] == nuevo for x in edi.detalle(con, mid)["relacionados"])

def test_correccion_de_entrante_es_borrador_y_no_se_aplica(con):
    mid = ejecutar(con, ADMIN, "edi.recibir", {"mensaje": mensaje_418(se=40)})["ir"]          # SE01 mal
    trenes = uno(con, "SELECT COUNT(*) n FROM tren")["n"]
    texto = uno(con, "SELECT original FROM mensaje_edi WHERE id=?", mid)["original"]
    bien = mensaje_418(control="000000078")
    nuevo = ejecutar(con, OPERADOR, "edi.corregir", {"id": mid, "mensaje": bien, "motivo": "SE01 corregido para pedir reenvío"})["ir"]
    assert uno(con, "SELECT estado FROM mensaje_edi WHERE id=?", nuevo)["estado"] == "correccion"
    assert uno(con, "SELECT COUNT(*) n FROM tren")["n"] == trenes
    assert uno(con, "SELECT original FROM mensaje_edi WHERE id=?", mid)["original"] == texto
    with pytest.raises(ReglaError, match="borradores de corrección"):
        ejecutar(con, OPERADOR, "edi.reprocesar", {"id": nuevo})
    diff = edi.comparar_mensajes(con, mid, nuevo)
    assert any(x["op"] == "cambiado" and any(e["ref"] == "SE01" for e in x.get("elementos", [])) for x in diff["diferencias"])

def test_lista_y_filtros_de_pendientes(con):
    mid = saliente(con)
    ejecutar(con, ADMIN, "edi.recibir", {"mensaje": mensaje_418()})
    lista = VISTAS["edi.mensajes"]["fn"]
    assert [f["#"] for f in lista(con, {"pendiente": "autorizar"})["filas"]] == [mid]
    por_conciliar = lista(con, {"pendiente": "conciliar"})["filas"]
    assert {f["Sentido"] for f in por_conciliar} == {"entrante", "saliente"}
    fila = next(f for f in lista(con, {})["filas"] if f["#"] == mid)
    assert fila["Estado"] == "Pendiente de autorización" and fila["_reprocesable"] is False

def test_tipo_sin_guia_avisa_y_no_se_inventa():
    texto = mensaje_418().replace("*418*", "*322*").replace("ST*418", "ST*322")
    a = edi.analizar(texto)
    assert any(e["codigo"] == "GUIA" and "322" in e["mensaje"] for e in edi.todos(a))
    assert a["transacciones"][0]["nombre"] == "Actividad de terminal e intercambio"
