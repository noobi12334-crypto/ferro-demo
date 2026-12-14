"""Intermodal: inventario en tierra, entrada/salida por puerta, rampa y desrampa."""
from .nucleo import C, ReglaError, accion, actualizar, ahora, anotar_borrado, filas, fuente, insertar, si, una, vista
from .patio import liberar_automaticas, retener

ID = [C("id", "Registro", "entero", True, valor="oculto")]
CLASES = [("contenedor", "Contenedor"), ("remolque", "Remolque"), ("chasis", "Chasis")]
PLANES = [("COFC", "Contenedor sobre plataforma (COFC)"), ("TOFC", "Remolque sobre plataforma (TOFC)")]
DOC = [("remitente", "remitente"), ("consignatario", "consignatario"), ("origen", "origen (ciudad y estado)"),
       ("destino", "destino (ciudad y estado)"), ("stcc", "STCC"), ("ruta", "ruta"), ("plan", "indicador TOFC/COFC")]
CAMPOS_DOC = [C("remitente", "Remitente"), C("consignatario", "Consignatario"), C("origen", "Origen (ciudad y estado)"),
    C("destino", "Destino (ciudad y estado)"), C("stcc", "STCC"), C("ruta", "Ruta"), C("plan", "TOFC / COFC", opciones=PLANES),
    C("sello", "Sello"), C("chasis", "Chasis")]

def faltantes(u):
    f = [n for k, n in DOC if not u[k]]
    if u["stcc"] and not (u["stcc"].isdigit() and len(u["stcc"]) == 7):
        f.append("STCC válido de 7 dígitos")
    return f

def revisar(con, uid):
    """Mantiene la cola «falta documentación para rampa»."""
    u = una(con, "SELECT * FROM unidad WHERE id=?", uid)
    f = faltantes(u) if u["clase"] != "chasis" and u["cargado"] else []
    if f:
        liberar_automaticas(con, "rampa", unidad_id=uid)
        retener(con, "rampa", unidad_id=uid, motivo="Falta: " + ", ".join(f))
    else:
        liberar_automaticas(con, "rampa", unidad_id=uid)
    return f

def nota(con, u, uid, tipo, detalle=""):
    insertar(con, "unidad_evento", {"unidad_id": uid, "tipo": tipo, "detalle": detalle, "fecha": ahora(), "usuario": u["nombre"]})

def unidad(con, uid):
    return una(con, "SELECT * FROM unidad WHERE id=?", uid, error="Unidad inexistente.")

def bloqueada(con, uid):
    r = filas(con, "SELECT motivo FROM retencion WHERE unidad_id=? AND liberada_en IS NULL", uid)
    return "; ".join(x["motivo"] for x in r)

@fuente("unidades_tierra")
def _ut(con):
    return [(r["id"], f"{r['inicial']} {r['numero']} · {r['lugar'] or ''}") for r in
            con.execute("SELECT * FROM unidad WHERE estado='en_tierra' ORDER BY inicial, numero")]

@fuente("plataformas")
def _pl(con):
    return [(r["id"], f"{r['inicial']} {r['numero']} · {r['via']}") for r in con.execute(
        "SELECT c.*, v.codigo via FROM carro c JOIN via v ON v.id=c.via_id WHERE c.tipo='plataforma' AND c.en_linea=1 ORDER BY v.codigo, c.posicion")]

def _filas(con, donde):
    return [{"_id": r["id"], "_valores": {c["nombre"]: r[c["nombre"]] for c in CAMPOS_DOC}, "Unidad": f"{r['inicial']} {r['numero']}",
             "Clase": r["clase"], "L/V": "Cargado" if r["cargado"] else "Vacío", "Situación": r["estado"].replace("_", " "),
             "Estación": r["est"] or "", "Lugar": r["plataforma"] or r["lugar"] or "", "Plan": r["plan"] or "", "Destino": r["destino"] or "",
             "Chasis": r["chasis"] or "", "Sello": r["sello"] or "", "Pendientes": bloqueada(con, r["id"])}
            for r in con.execute(f"""SELECT u.*, e.codigo est, c.inicial||' '||c.numero plataforma FROM unidad u
                LEFT JOIN estacion e ON e.id=u.estacion_id LEFT JOIN carro c ON c.id=u.carro_id WHERE {donde} ORDER BY u.inicial, u.numero""")]

FILA = [("intermodal.documentar", "Documentar"), ("intermodal.rampa", "Rampear", {"Situación": "en tierra"}),
        ("intermodal.desrampa", "Desrampar", {"Situación": "rampeada"}), ("intermodal.salida", "Salida por puerta", {"Situación": "en tierra"}),
        ("intermodal.condicion", "Mal orden / almacén")]

@vista("intermodal", "tierra", "Inventario en tierra", fila=FILA)
def tierra(con, f):
    return _filas(con, "u.estado='en_tierra'")

@vista("intermodal", "todas", "Todas las unidades", fila=FILA)
def todas(con, f):
    return _filas(con, "u.estado<>'fuera'")

@vista("intermodal", "sin_documentos", "Cola: falta documentación", fila=FILA,
       nota="Con datos faltantes la unidad no puede salir, rampearse ni moverse en tren.")
def sin_docs(con, f):
    return _filas(con, "u.estado<>'fuera' AND u.id IN (SELECT unidad_id FROM retencion WHERE liberada_en IS NULL AND unidad_id IS NOT NULL)")

@vista("intermodal", "eventos", "Historial de unidades")
def eventos(con, f):
    return [{"Fecha": r["fecha"][:16].replace("T", " "), "Unidad": f"{r['inicial']} {r['numero']}", "Hecho": r["tipo"],
             "Detalle": r["detalle"] or "", "Usuario": r["usuario"]} for r in con.execute(
             "SELECT e.*, u.inicial, u.numero FROM unidad_evento e JOIN unidad u ON u.id=e.unidad_id ORDER BY e.id DESC LIMIT 300")]

@accion("intermodal", "entrada", "Entrada por puerta", "intermodal",
        [C("inicial", "Inicial", req=True), C("numero", "Número", req=True), C("clase", "Clase", req=True, opciones=CLASES),
         C("cargado", "Cargada", "casilla", valor=1), C("estacion_id", "Terminal", "entero", True, "estaciones"),
         C("lugar", "Lugar en patio", req=True)] + CAMPOS_DOC)
def entrada(con, u, d):
    d["inicial"] = d["inicial"].upper()
    una(con, "SELECT 1 FROM estacion WHERE id=?", d["estacion_id"], error="Terminal inexistente.")
    ex = con.execute("SELECT * FROM unidad WHERE inicial=? AND numero=?", (d["inicial"], d["numero"])).fetchone()
    if ex and ex["estado"] != "fuera":
        raise ReglaError("La unidad ya está dentro de la terminal.")
    datos = {**d, "estado": "en_tierra", "carro_id": None}
    if ex:
        actualizar(con, "unidad", ex["id"], datos); uid = ex["id"]
    else:
        uid = insertar(con, "unidad", datos)
    nota(con, u, uid, "entrada", d["lugar"])
    f = revisar(con, uid)
    return {"mensaje": "Entrada registrada." + (" Queda en la cola de documentación: falta " + ", ".join(f) + "." if f else "")}

@accion("intermodal", "documentar", "Completar documentación", "intermodal", ID + CAMPOS_DOC, oculta=True)
def documentar(con, u, d):
    x = unidad(con, d.pop("id"))
    actualizar(con, "unidad", x["id"], d)
    nota(con, u, x["id"], "documentación")
    f = revisar(con, x["id"])
    return {"mensaje": "Falta: " + ", ".join(f) if f else "Documentación completa."}

@accion("intermodal", "rampa", "Rampear en plataforma", "intermodal", ID + [C("carro_id", "Plataforma", "entero", True, "plataformas")], oculta=True)
def rampa(con, u, d):
    x = unidad(con, d["id"])
    if x["estado"] != "en_tierra":
        raise ReglaError("Solo se rampea una unidad del inventario en tierra.")
    if x["clase"] == "chasis":
        raise ReglaError("Un chasis no se rampea como unidad de carga.")
    if bloqueada(con, x["id"]):
        raise ReglaError("No se puede rampear: " + bloqueada(con, x["id"]))
    c = una(con, """SELECT c.*, v.estacion_id FROM carro c JOIN via v ON v.id=c.via_id WHERE c.id=? AND c.tipo='plataforma' AND c.en_linea=1""",
            d["carro_id"], error="Plataforma inexistente o fuera de línea.")
    if c["estacion_id"] != x["estacion_id"]:
        raise ReglaError("La plataforma está en otra estación.")
    if c["mal_orden"]:
        raise ReglaError("La plataforma está en mal orden.")
    actualizar(con, "unidad", x["id"], {"estado": "rampeada", "carro_id": c["id"], "lugar": None})
    if x["cargado"]:
        actualizar(con, "carro", c["id"], {"cargado": 1})
    nota(con, u, x["id"], "rampa", f"{c['inicial']} {c['numero']}")

@accion("intermodal", "desrampa", "Desrampar a tierra", "intermodal", ID + [C("lugar", "Lugar en patio", req=True)], oculta=True)
def desrampa(con, u, d):
    x = unidad(con, d["id"])
    if x["estado"] != "rampeada":
        raise ReglaError("La unidad no está rampeada.")
    c = una(con, "SELECT c.*, v.estacion_id FROM carro c LEFT JOIN via v ON v.id=c.via_id WHERE c.id=?", x["carro_id"])
    if not c["en_linea"]:
        raise ReglaError("La plataforma no está en línea; no se puede desrampar aquí.")
    actualizar(con, "unidad", x["id"], {"estado": "en_tierra", "carro_id": None, "lugar": d["lugar"], "estacion_id": c["estacion_id"]})
    if not con.execute("SELECT 1 FROM unidad WHERE carro_id=? AND cargado=1", (c["id"],)).fetchone():
        actualizar(con, "carro", c["id"], {"cargado": 0})
    nota(con, u, x["id"], "desrampa", d["lugar"])

@accion("intermodal", "salida", "Salida por puerta", "intermodal", ID + [C("transportista", "Transportista y conductor", req=True)], oculta=True)
def salida(con, u, d):
    x = unidad(con, d["id"])
    if x["estado"] != "en_tierra":
        raise ReglaError("Solo sale por puerta una unidad del inventario en tierra.")
    if bloqueada(con, x["id"]):
        raise ReglaError("No puede salir: " + bloqueada(con, x["id"]))
    actualizar(con, "unidad", x["id"], {"estado": "fuera", "lugar": None})
    nota(con, u, x["id"], "salida", d["transportista"])

@accion("intermodal", "condicion", "Mal orden o almacén", "intermodal",
        ID + [C("codigo", "Condición", req=True, opciones=[("BLGT", "Mal orden ligero"), ("BHVY", "Mal orden pesado"),
                                                          ("STEA", "Almacenada"), ("NORMAL", "Quitar condición")]),
              C("nota", "Observaciones", req=True)], oculta=True)
def condicion(con, u, d):
    x = unidad(con, d["id"])
    nota(con, u, x["id"], d["codigo"], d["nota"])
    con.execute("UPDATE retencion SET liberada_en=?, liberada_por=? WHERE unidad_id=? AND tipo='mal_orden' AND liberada_en IS NULL",
                (ahora(), u["nombre"], x["id"]))
    if d["codigo"].startswith("B"):
        retener(con, "mal_orden", unidad_id=x["id"], motivo=f"{d['codigo']}: {d['nota']}")
