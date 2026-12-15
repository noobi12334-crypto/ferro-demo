"""Guías y eBOL, pedidos de carros, demoras y cargos, tarifas."""
import json
from datetime import date, timedelta
from .nucleo import (C, ReglaError, accion, actualizar, ahora, anotar_borrado, filas, fuente, hoy, insertar, si, una, vista)
from .patio import buscar_carro, evento, liberar_automaticas, retener, validar_marca

ID = [C("id", "Registro", "entero", True, valor="oculto")]
PAGOS = [("PP", "Prepagado"), ("CC", "Por cobrar"), ("R11", "Regla 11")]

# ---------------------------------------------------------------- guías / eBOL
@fuente("patrones")
def _patrones(con):
    return [(r["id"], r["nombre"]) for r in con.execute("SELECT * FROM patron ORDER BY usos DESC, nombre")]

CAMPOS_PATRON = ["remitente_id", "consignatario_id", "pagador_id", "origen_id", "destino_id", "stcc", "peso_kg", "pago", "ruta", "block_to", "switch_to"]
CAMPOS_GUIA = [
    C("patron_id", "Partir de un patrón (rellena lo que dejes vacío)", "entero", opciones="patrones"),
    C("inicial", "Inicial del equipo", req=True), C("numero_carro", "Número del equipo", req=True),
    C("cargado", "Embarque cargado", "casilla", valor=1),
    C("remitente_id", "Remitente (embarcador)", "entero", opciones="clientes"),
    C("consignatario_id", "Consignatario", "entero", opciones="clientes"),
    C("pagador_id", "Paga el flete", "entero", opciones="clientes"),
    C("origen_id", "Estación origen", "entero", opciones="estaciones"), C("destino_id", "Estación destino", "entero", opciones="estaciones"),
    C("stcc", "Código de mercancía STCC (7 dígitos)"), C("peso_kg", "Peso (kg)", "entero"), C("unidades", "Cantidad", "entero"),
    C("sello", "Sello"), C("pago", "Forma de pago", opciones=PAGOS), C("ruta", "Ruta (SCAC separados por guion)"),
    C("block_to", "Entregar a"), C("switch_to", "Dejar en"), C("referencia", "Referencia del cliente")]

def validar_guia(con, g):
    """Devuelve la lista de errores que impiden emitir."""
    e = []
    try:
        validar_marca(g["inicial"], g["numero_carro"])
    except ReglaError as x:
        e.append(str(x))
    for col, nombre in (("remitente_id", "remitente"), ("consignatario_id", "consignatario")):
        c = con.execute("SELECT * FROM cliente WHERE id=?", (g[col],)).fetchone()
        if not c:
            e.append(f"Falta el {nombre}.")
        elif not (c["nombre"] and c["ciudad"] and c["estado"]):
            e.append(f"El {nombre} no tiene nombre, ciudad y estado completos en el catálogo.")
    for col, nombre in (("origen_id", "origen"), ("destino_id", "destino")):
        if not con.execute("SELECT 1 FROM estacion WHERE id=?", (g[col],)).fetchone():
            e.append(f"Falta la estación de {nombre}.")
    if g["cargado"]:
        if not (g["stcc"] and len(g["stcc"]) == 7 and g["stcc"].isdigit()):
            e.append("El STCC debe tener 7 dígitos.")
        elif not (m := con.execute("SELECT * FROM mercancia WHERE stcc=?", (g["stcc"],)).fetchone()):
            e.append("El STCC no está en el catálogo de mercancías.")
        elif m["peligrosa"] and not (m["onu"] and m["clase"] and m["gre"]):
            e.append("La mercancía es peligrosa pero en el catálogo le falta el número ONU, la clase o la guía GRE.")
        if not g["peso_kg"]:
            e.append("Falta el peso.")
    if not g["ruta"]:
        e.append("Falta la ruta.")
    elif any(not con.execute("SELECT 1 FROM ferrocarril WHERE scac=?", (s,)).fetchone() for s in g["ruta"].upper().split("-")):
        e.append("La ruta usa un ferrocarril que no está en el catálogo.")
    if g["pago"] not in dict(PAGOS):
        e.append("Forma de pago no válida.")
    otra = con.execute("""SELECT numero FROM guia WHERE inicial=? AND numero_carro=? AND estado IN ('activa','emitida') AND id<>?""",
                       (g["inicial"], g["numero_carro"], g.get("id") or 0)).fetchone()
    if otra:
        e.append(f"Posible doble facturación: el equipo ya tiene la guía vigente {otra['numero']}.")
    return e

def guardar_errores(con, gid):
    g = dict(una(con, "SELECT * FROM guia WHERE id=?", gid, error="Guía inexistente."))
    e = validar_guia(con, g)
    actualizar(con, "guia", gid, {"errores": json.dumps(e, ensure_ascii=False)})
    return e

def retenciones_por_guia(con, u, g, c):
    """Al quedar vigente una guía sobre un carro en línea: libera «sin guía» y coloca las retenciones que correspondan."""
    avisos = []
    liberar_automaticas(con, "sin_guia", c["id"], quien=u["nombre"])
    liberar_automaticas(con, "edi", c["id"], quien=u["nombre"])
    if con.execute("SELECT 1 FROM mercancia WHERE stcc=? AND peligrosa=1", (g["stcc"],)).fetchone():
        retener(con, "peligroso", c["id"], motivo="Guía con mercancía peligrosa: revisar documentación"); avisos.append("retenido por material peligroso")
    if con.execute("SELECT 1 FROM cliente WHERE id=? AND credito_detenido=1", (g["pagador_id"],)).fetchone():
        retener(con, "credito", c["id"], motivo="El pagador tiene el crédito detenido"); avisos.append("retenido por crédito")
    if c["capacidad_kg"] and g["peso_kg"] and g["peso_kg"] > c["capacidad_kg"]:
        retener(con, "peso", c["id"], motivo=f"Peso {g['peso_kg']} kg mayor que la capacidad {c['capacidad_kg']} kg"); avisos.append("retenido por peso")
    return avisos

def activar_recibida(con, u, gid):
    """Una guía de llegada solo queda vigente si está completa y el carro ya está en línea."""
    g = con.execute("SELECT * FROM guia WHERE id=?", (gid,)).fetchone()
    c = buscar_carro(con, g["inicial"], g["numero_carro"])
    if not c or not c["en_linea"]:
        return []
    faltan = guardar_errores(con, gid)
    if faltan:
        retener(con, "edi", c["id"], motivo="Guía EDI incompleta: " + " ".join(faltan))
        return ["retenido: guía EDI incompleta"]
    actualizar(con, "guia", gid, {"estado": "activa"})
    actualizar(con, "carro", c["id"], {"block_to": g["block_to"], "switch_to": g["switch_to"]})
    return retenciones_por_guia(con, u, g, c)

def siguiente_numero(con):
    return str(con.execute("SELECT COALESCE(MAX(CAST(numero AS INTEGER)),100000)+1 n FROM guia WHERE origen_captura<>'edi'").fetchone()["n"])

def crear_guia(con, datos, captura="manual", numero=None, estado="borrador"):
    patron_id = datos.pop("patron_id", None)
    if patron_id:
        p = una(con, "SELECT * FROM patron WHERE id=?", patron_id, error="Patrón inexistente.")
        for k, v in json.loads(p["datos"]).items():
            if datos.get(k) in (None, ""):
                datos[k] = v
        con.execute("UPDATE patron SET usos=usos+1 WHERE id=?", (p["id"],))
    datos["inicial"] = datos["inicial"].upper()
    datos["ruta"] = (datos.get("ruta") or "").upper() or None
    datos["unidades"] = datos.get("unidades") or 1
    datos["pago"] = datos.get("pago") or "PP"
    gid = insertar(con, "guia", {**datos, "numero": numero or siguiente_numero(con), "fecha": hoy(), "estado": estado,
                                 "origen_captura": captura, "creado_en": ahora()})
    guardar_errores(con, gid)
    return gid

def fila_guia(con, g):
    err = json.loads(g["errores"] or "[]")
    nombre = lambda t, i: (con.execute(f"SELECT codigo FROM {t} WHERE id=?", (i,)).fetchone() or {"codigo": ""})["codigo"]
    valores = {k: g[k] for k in [c["nombre"] for c in CAMPOS_GUIA] if k != "patron_id"}
    return {"_id": g["id"], "_valores": valores, "Guía": g["numero"], "Fecha": g["fecha"], "Estado": g["estado"].replace("_", " "),
            "Captura": g["origen_captura"], "Equipo": f"{g['inicial']} {g['numero_carro']}", "Remitente": nombre("cliente", g["remitente_id"]),
            "Consignatario": nombre("cliente", g["consignatario_id"]), "Origen": nombre("estacion", g["origen_id"]),
            "Destino": nombre("estacion", g["destino_id"]), "STCC": g["stcc"] or "", "Peso kg": g["peso_kg"] or "",
            "Pendientes": " ".join(err) if g["estado"] in ("borrador", "recibida_edi") else ""}

ACCIONES_GUIA = [("guias.editar", "Editar", {"Estado": "borrador"}), ("guias.editar", "Completar", {"Estado": "recibida edi"}),
                 ("guias.emitir", "Verificar y emitir", {"Estado": "borrador"}), ("guias.patron", "Guardar como patrón"),
                 ("edi.generar_417", "Generar 417", {"Estado": "emitida"}), ("edi.generar_417", "Generar 417", {"Estado": "activa"}),
                 ("guias.anular", "Anular", {"Estado": "borrador"}), ("guias.anular", "Anular", {"Estado": "emitida"})]

@vista("guias", "guias", "Guías / eBOL", filtros=[C("estado", "Estado", opciones=[(x, x.replace("_", " ")) for x in
       ("borrador", "emitida", "activa", "recibida_edi", "entregada", "cerrada", "anulada")]), C("equipo", "Equipo")], fila=ACCIONES_GUIA)
def guias(con, f):
    sql, args = "SELECT * FROM guia WHERE 1=1", []
    if f.get("estado"):
        sql += " AND estado=?"; args.append(f["estado"])
    if f.get("equipo"):
        sql += " AND inicial||numero_carro=?"; args.append(f["equipo"].upper().replace(" ", ""))
    return [fila_guia(con, g) for g in con.execute(sql + " ORDER BY id DESC LIMIT 500", args)]

@vista("guias", "incompletas", "Incompletas", fila=ACCIONES_GUIA)
def incompletas(con, f):
    return [fila_guia(con, g) for g in con.execute("SELECT * FROM guia WHERE estado IN ('borrador','recibida_edi') AND errores<>'[]' ORDER BY id DESC")]

@vista("guias", "patrones", "Patrones repetitivos", fila=[("guias.borrar_patron", "Borrar")])
def patrones(con, f):
    return [{"_id": p["id"], "Patrón": p["nombre"], "Usos": p["usos"],
             "Datos": ", ".join(f"{k.replace('_id', '')}={v}" for k, v in json.loads(p["datos"]).items() if v)}
            for p in con.execute("SELECT * FROM patron ORDER BY nombre")]

@accion("guias", "nueva", "Nueva guía / conocimiento de embarque", "guias", CAMPOS_GUIA)
def nueva(con, u, d):
    gid = crear_guia(con, d)
    g = con.execute("SELECT numero, errores FROM guia WHERE id=?", (gid,)).fetchone()
    e = json.loads(g["errores"])
    return {"mensaje": f"Guía {g['numero']} guardada como borrador." + (" Pendientes: " + " ".join(e) if e else " Lista para emitir.")}

@accion("guias", "varias", "Crear varias guías desde un patrón", "guias",
        [C("patron_id", "Patrón", "entero", True, "patrones"), C("carros", "Equipos, uno por renglón (ej. DEMO 1001)", "area", True)])
def varias(con, u, d):
    lineas = [x.split() for x in d["carros"].upper().splitlines() if x.strip()]
    if len(lineas) > 200 or any(len(x) != 2 for x in lineas):
        raise ReglaError("Escribe inicial y número separados por espacio, máximo 200 renglones.", 400)
    for ini, num in lineas:
        vacio = {c["nombre"]: None for c in CAMPOS_GUIA}
        vacio.update(patron_id=d["patron_id"], inicial=ini, numero_carro=num, cargado=1)
        crear_guia(con, vacio)
    return {"mensaje": f"{len(lineas)} borradores creados. Revisa los pendientes antes de emitir."}

@accion("guias", "editar", "Editar guía", "guias", ID + CAMPOS_GUIA[1:], oculta=True)
def editar(con, u, d):
    g = una(con, "SELECT * FROM guia WHERE id=?", d.pop("id"), error="Guía inexistente.")
    if g["estado"] not in ("borrador", "recibida_edi"):
        raise ReglaError("Una guía emitida no se edita: anúlala y crea otra (re-documentar).")
    d["inicial"] = d["inicial"].upper(); d["ruta"] = (d["ruta"] or "").upper() or None
    d["pago"] = d["pago"] or g["pago"] or "PP"; d["unidades"] = d["unidades"] or g["unidades"] or 1
    actualizar(con, "guia", g["id"], d)
    e = guardar_errores(con, g["id"])
    if g["estado"] == "recibida_edi" and not e:
        activar_recibida(con, u, g["id"])
    return {"mensaje": "Guardada." + (" Pendientes: " + " ".join(e) if e else " Sin pendientes.")}

@accion("guias", "emitir", "Verificar y emitir", "guias", ID,
        "Emitir deja la guía vigente en este sistema. No la transmite a nadie.", oculta=True)
def emitir(con, u, d):
    g = una(con, "SELECT * FROM guia WHERE id=?", d["id"], error="Guía inexistente.")
    if g["estado"] != "borrador":
        raise ReglaError("Solo se emiten borradores.")
    e = guardar_errores(con, g["id"])
    if e:
        raise ReglaError("No se puede emitir: " + " ".join(e))
    c = buscar_carro(con, g["inicial"], g["numero_carro"])
    estado = "activa" if c and c["en_linea"] else "emitida"
    actualizar(con, "guia", g["id"], {"estado": estado})
    avisos = []
    if c and c["en_linea"]:
        actualizar(con, "carro", c["id"], {"block_to": g["block_to"], "switch_to": g["switch_to"]})
        if g["cargado"] and not c["cargado"]:
            actualizar(con, "carro", c["id"], {"cargado": 1})
            evento(con, u, c["id"], "carga", c["via_id"], c["via_id"])
        avisos = retenciones_por_guia(con, u, g, c)
    return {"mensaje": f"Guía {g['numero']} emitida." + (" Aviso: " + ", ".join(avisos) + "." if avisos else "")}

@accion("guias", "patron", "Guardar como patrón", "guias", ID + [C("nombre", "Nombre del patrón", req=True)], oculta=True)
def patron(con, u, d):
    g = una(con, "SELECT * FROM guia WHERE id=?", d["id"], error="Guía inexistente.")
    if con.execute("SELECT 1 FROM patron WHERE nombre=?", (d["nombre"],)).fetchone():
        raise ReglaError("Ya existe un patrón con ese nombre.")
    insertar(con, "patron", {"nombre": d["nombre"], "datos": json.dumps({k: g[k] for k in CAMPOS_PATRON}, ensure_ascii=False)})

@accion("guias", "anular", "Anular guía", "guias", ID + [C("motivo", "Motivo", req=True)], oculta=True)
def anular(con, u, d):
    g = una(con, "SELECT * FROM guia WHERE id=?", d["id"], error="Guía inexistente.")
    if g["estado"] not in ("borrador", "emitida"):
        raise ReglaError("Solo se anulan borradores o guías emitidas que no están en servicio.")
    anotar_borrado(con, u, "guía anulada " + g["numero"], d["motivo"], dict(g))
    actualizar(con, "guia", g["id"], {"estado": "anulada"})

@accion("guias", "borrar_patron", "Borrar patrón", "guias", ID, oculta=True)
def borrar_patron(con, u, d):
    p = una(con, "SELECT * FROM patron WHERE id=?", d["id"], error="Patrón inexistente.")
    anotar_borrado(con, u, "patrón " + p["nombre"], "borrado por el usuario", dict(p))
    con.execute("DELETE FROM patron WHERE id=?", (p["id"],))

# ---------------------------------------------------------------- pedidos de carros
TIPOS_CARRO = [("tolva", "Tolva"), ("tanque", "Tanque"), ("plataforma", "Plataforma"), ("furgon", "Furgón"), ("gondola", "Góndola")]

def _asignados(con, pid):
    return con.execute("SELECT COUNT(*) n FROM pedido_carro WHERE pedido_id=?", (pid,)).fetchone()["n"]

def _libre(con, carro):
    if not carro["en_linea"] or carro["cargado"] or carro["mal_orden"] or carro["almacenado"]:
        return False
    return not con.execute("""SELECT 1 FROM pedido_carro pc JOIN pedido p ON p.id=pc.pedido_id
                              WHERE pc.carro_id=? AND p.estado='abierto'""", (carro["id"],)).fetchone()

def asignar_automatico(con, carro):
    if not _libre(con, carro):
        return None
    for p in con.execute("SELECT * FROM pedido WHERE estado='abierto' AND tipo=? ORDER BY fecha_requerida, id", (carro["tipo"],)).fetchall():
        if _asignados(con, p["id"]) < p["cantidad"]:
            insertar(con, "pedido_carro", {"pedido_id": p["id"], "carro_id": carro["id"]})
            return p["id"]
    return None

@fuente("pedidos_abiertos")
def _pa(con):
    return [(r["id"], f"#{r['id']} {r['codigo']} · {r['cantidad']} {r['tipo']}") for r in con.execute(
        "SELECT p.*, c.codigo FROM pedido p JOIN cliente c ON c.id=p.cliente_id WHERE p.estado='abierto'")]

@vista("pedidos", "pedidos", "Pedidos", filtros=[C("estado", "Estado", opciones=[("abierto", "Abiertos"), ("completado", "Completados"), ("cancelado", "Cancelados")])],
       fila=[("pedidos.asignar_auto", "Asignar vacíos", {"Estado": "abierto"}), ("pedidos.completar", "Completar", {"Estado": "abierto"}),
             ("pedidos.cancelar", "Cancelar", {"Estado": "abierto"})])
def pedidos(con, f):
    sql, args = "SELECT p.*, c.codigo FROM pedido p JOIN cliente c ON c.id=p.cliente_id", []
    if f.get("estado"):
        sql += " WHERE p.estado=?"; args.append(f["estado"])
    out = []
    for p in con.execute(sql + " ORDER BY p.fecha_requerida, p.id", args):
        eq = [f"{r['inicial']} {r['numero']}" for r in con.execute(
            "SELECT c.* FROM pedido_carro x JOIN carro c ON c.id=x.carro_id WHERE x.pedido_id=?", (p["id"],))]
        out.append({"_id": p["id"], "#": p["id"], "Cliente": p["codigo"], "Tipo": p["tipo"], "Pedidos": p["cantidad"], "Asignados": len(eq),
                    "Faltan": max(0, p["cantidad"] - len(eq)), "Requerido": p["fecha_requerida"], "Estado": p["estado"],
                    "Vencido": si(p["estado"] == "abierto" and p["fecha_requerida"] < hoy()), "Equipos": ", ".join(eq)})
    return out

@accion("pedidos", "nuevo", "Nuevo pedido de carros", "comercial",
        [C("cliente_id", "Cliente", "entero", True, "clientes"), C("tipo", "Tipo de carro", req=True, opciones=TIPOS_CARRO),
         C("cantidad", "Cantidad", "entero", True), C("stcc", "STCC a cargar"), C("fecha_requerida", "Fecha requerida", "fecha", True)])
def nuevo_pedido(con, u, d):
    if d["cantidad"] < 1:
        raise ReglaError("La cantidad debe ser al menos 1.", 400)
    una(con, "SELECT 1 FROM cliente WHERE id=?", d["cliente_id"], error="Cliente inexistente.")
    insertar(con, "pedido", {**d, "estado": "abierto", "creado_en": ahora()})

def _abierto(con, pid):
    p = una(con, "SELECT * FROM pedido WHERE id=?", pid, error="Pedido inexistente.")
    if p["estado"] != "abierto":
        raise ReglaError("El pedido ya no está abierto.")
    return p

@accion("pedidos", "asignar", "Asignar un carro a un pedido", "mover",
        [C("pedido_id", "Pedido", "entero", True, "pedidos_abiertos"), C("carro_id", "Carro", "entero", True, "carros")])
def asignar(con, u, d):
    p = _abierto(con, d["pedido_id"])
    c = una(con, "SELECT * FROM carro WHERE id=?", d["carro_id"], error="Carro inexistente.")
    if c["tipo"] != p["tipo"]:
        raise ReglaError(f"El pedido pide {p['tipo']} y el carro es {c['tipo']}.")
    if not _libre(con, c):
        raise ReglaError("El carro no está disponible: debe estar en línea, vacío, sin mal orden y sin otro pedido.")
    if _asignados(con, p["id"]) >= p["cantidad"]:
        raise ReglaError("El pedido ya está cubierto.")
    insertar(con, "pedido_carro", {"pedido_id": p["id"], "carro_id": c["id"]})

@accion("pedidos", "asignar_auto", "Asignar vacíos disponibles", "mover", ID, oculta=True)
def asignar_auto(con, u, d):
    p = _abierto(con, d["id"])
    n = 0
    for c in filas(con, "SELECT * FROM carro WHERE tipo=? AND en_linea=1 AND cargado=0", p["tipo"]):
        if _asignados(con, p["id"]) >= p["cantidad"]:
            break
        if _libre(con, c):
            insertar(con, "pedido_carro", {"pedido_id": p["id"], "carro_id": c["id"]}); n += 1
    return {"mensaje": f"{n} carros asignados."}

@accion("pedidos", "completar", "Completar pedido", "comercial", ID, oculta=True)
def completar(con, u, d):
    p = _abierto(con, d["id"])
    actualizar(con, "pedido", p["id"], {"estado": "completado"})
    falta = p["cantidad"] - _asignados(con, p["id"])
    return {"mensaje": "Pedido completado." + (f" Quedaron {falta} sin asignar." if falta > 0 else "")}

@accion("pedidos", "cancelar", "Cancelar pedido", "comercial", ID + [C("motivo", "Motivo", req=True)], oculta=True)
def cancelar_pedido(con, u, d):
    p = _abierto(con, d["id"])
    actualizar(con, "pedido", p["id"], {"estado": "cancelado"})
    con.execute("DELETE FROM pedido_carro WHERE pedido_id=?", (p["id"],))

# ---------------------------------------------------------------- demoras y cargos
def calcular_demoras(con):
    """Demora directa por colocación: días entre colocación y liberación menos días libres."""
    out = []
    for col in con.execute("""SELECT m.*, c.inicial, c.numero, cl.codigo cli FROM movimiento m JOIN carro c ON c.id=m.carro_id
            LEFT JOIN cliente cl ON cl.id=m.cliente_id WHERE m.tipo='colocacion' AND m.estado='confirmado' ORDER BY m.id"""):
        fin = con.execute("""SELECT * FROM movimiento WHERE carro_id=? AND id>? AND estado='confirmado'
            AND tipo IN ('liberacion','intercambio_salida','colocacion','traslado') ORDER BY id LIMIT 1""", (col["carro_id"], col["id"])).fetchone()
        liberado = bool(fin) and fin["tipo"] == "liberacion"
        sin_liberar = bool(fin) and not liberado      # se movió sin liberación: requiere revisión manual
        hasta = date.fromisoformat(fin["fecha_evento"][:10]) if fin else date.fromisoformat(hoy())
        regla = (con.execute("SELECT * FROM demora_regla WHERE cliente_id=?", (col["cliente_id"],)).fetchone()
                 or con.execute("SELECT * FROM demora_regla WHERE cliente_id IS NULL ORDER BY id").fetchone())
        dias = (hasta - date.fromisoformat(col["fecha_evento"][:10])).days
        libres, tarifa = (regla["dias_libres"], regla["tarifa_dia"]) if regla else (0, 0)
        cobrables = max(0, dias - libres)
        out.append({"mov": col["id"], "carro_id": col["carro_id"], "cliente_id": col["cliente_id"], "Equipo": f"{col['inicial']} {col['numero']}",
                    "Cliente": col["cli"] or "", "Colocado": col["fecha_evento"][:10],
                    "Liberado": hasta.isoformat() if liberado else ("movido sin liberación: revisar" if sin_liberar else "en curso"),
                    "Días": dias, "Libres": libres, "Cobrables": 0 if sin_liberar else cobrables,
                    "Importe": 0 if sin_liberar else cobrables * tarifa, "_terminada": liberado})
    return out

@vista("cobros", "demoras", "Demoras", nota="Cálculo directo por carro. No incluye convenios de promedio ni días inhábiles.")
def demoras(con, f):
    out = calcular_demoras(con)
    facturadas = {r["origen"] for r in con.execute("SELECT origen FROM cargo_aplicado")}
    for r in out:
        r["Cargo generado"] = si(f"demora:{r['mov']}" in facturadas)
    return {"filas": [{k: v for k, v in r.items() if k not in ("mov", "carro_id", "cliente_id", "_terminada")} for r in out],
            "resumen": [("Carros en demora", sum(r["Cobrables"] > 0 for r in out)), ("Importe estimado", sum(r["Importe"] for r in out))]}

@accion("cobros", "generar_demoras", "Generar cargos de demoras terminadas", "comercial",
        nota="Solo carros ya liberados. No duplica cargos ya generados.")
def generar_demoras(con, u, d):
    n = 0
    for r in calcular_demoras(con):
        origen = f"demora:{r['mov']}"
        if r["_terminada"] and r["Importe"] > 0 and not con.execute("SELECT 1 FROM cargo_aplicado WHERE origen=?", (origen,)).fetchone():
            insertar(con, "cargo_aplicado", {"codigo": "DEMORA", "carro_id": r["carro_id"], "cliente_id": r["cliente_id"],
                                             "importe": r["Importe"], "fecha": hoy(), "origen": origen}); n += 1
    return {"mensaje": f"{n} cargos de demora generados."}

@fuente("cargos")
def _cargos(con):
    return [(r["codigo"], f"{r['codigo']} · {r['descripcion']}") for r in con.execute("SELECT * FROM cargo ORDER BY codigo")]

@accion("cobros", "aplicar", "Aplicar cargo incidental", "comercial",
        [C("codigo", "Cargo", req=True, opciones="cargos"), C("carro_id", "Carro", "entero", True, "carros"),
         C("cliente_id", "Cobrar a", "entero", True, "clientes"), C("importe", "Importe (vacío = el del catálogo)", "numero")])
def aplicar_cargo(con, u, d):
    cg = una(con, "SELECT * FROM cargo WHERE codigo=?", d["codigo"], error="Cargo inexistente.")
    insertar(con, "cargo_aplicado", {"codigo": cg["codigo"], "carro_id": d["carro_id"], "cliente_id": d["cliente_id"],
             "importe": cg["importe"] if d["importe"] is None else d["importe"], "fecha": hoy(), "origen": "manual"})

@vista("cobros", "cargos", "Cargos aplicados", filtros=[C("cliente", "Cliente", "entero", opciones="clientes")],
       fila=[("cobros.quitar", "Quitar")], nota="Relación preliminar para revisión. No es una factura fiscal.")
def cargos(con, f):
    sql = """SELECT a.*, c.inicial, c.numero, cl.codigo cli FROM cargo_aplicado a LEFT JOIN carro c ON c.id=a.carro_id
             LEFT JOIN cliente cl ON cl.id=a.cliente_id"""
    args = []
    if f.get("cliente"):
        sql += " WHERE a.cliente_id=?"; args.append(f["cliente"])
    out = [{"_id": r["id"], "Fecha": r["fecha"], "Cliente": r["cli"] or "", "Equipo": f"{r['inicial'] or ''} {r['numero'] or ''}",
            "Cargo": r["codigo"], "Importe": r["importe"], "Origen": r["origen"]} for r in con.execute(sql + " ORDER BY a.id DESC", args)]
    return {"filas": out, "resumen": [("Cargos", len(out)), ("Total", round(sum(r["Importe"] for r in out), 2))]}

@accion("cobros", "quitar", "Quitar cargo", "comercial", ID + [C("motivo", "Motivo", req=True)], oculta=True)
def quitar(con, u, d):
    r = una(con, "SELECT * FROM cargo_aplicado WHERE id=?", d["id"], error="Cargo inexistente.")
    anotar_borrado(con, u, "cargo " + r["codigo"], d["motivo"], dict(r))
    con.execute("DELETE FROM cargo_aplicado WHERE id=?", (r["id"],))

# ---------------------------------------------------------------- tarifas
UNIDADES = [("carro", "Por carro"), ("tonelada", "Por tonelada")]

@fuente("condiciones")
def _cond(con):
    return [(r["codigo"], f"{r['codigo']} · {r['titulo']}") for r in con.execute("SELECT * FROM condicion_envio ORDER BY codigo")]

CAMPOS_TARIFA = [C("referencia", "Referencia del expediente", req=True), C("scac", "Publica", req=True, opciones="ferrocarriles"),
    C("desde", "Vigente desde", "fecha", True), C("hasta", "Vence", "fecha", True),
    C("origen_id", "Origen", "entero", True, "estaciones"), C("destino_id", "Destino", "entero", True, "estaciones"),
    C("stcc_desde", "STCC desde", req=True), C("stcc_hasta", "STCC hasta", req=True),
    C("condicion", "Código de condición de envío", opciones="condiciones"), C("condicion_valor", "Valor de la condición"),
    C("importe", "Tarifa", "numero", True), C("moneda", "Moneda", req=True, opciones=[("MXN", "MXN"), ("USD", "USD")]),
    C("unidad", "Unidad", req=True, opciones=UNIDADES), C("ruta", "Ruta")]

def validar_tarifa(con, t):
    e = []
    if t["hasta"] < t["desde"]:
        e.append("El vencimiento es anterior al inicio de vigencia.")
    if t["origen_id"] == t["destino_id"]:
        e.append("Origen y destino son iguales.")
    for k in ("stcc_desde", "stcc_hasta"):
        if not (t[k].isdigit() and len(t[k]) == 7):
            e.append("Los STCC deben tener 7 dígitos."); break
    if not e and t["stcc_hasta"] < t["stcc_desde"]:
        e.append("El rango STCC está invertido.")
    if t["importe"] <= 0:
        e.append("La tarifa debe ser mayor que cero.")
    choque = con.execute("""SELECT referencia FROM tarifa WHERE estado='publicada' AND id<>? AND referencia<>? AND origen_id=? AND destino_id=?
        AND moneda=? AND COALESCE(condicion,'')=? AND NOT (hasta<? OR desde>?) AND NOT (stcc_hasta<? OR stcc_desde>?)""",
        (t.get("id") or 0, t["referencia"], t["origen_id"], t["destino_id"], t["moneda"], t["condicion"] or "",
         t["desde"], t["hasta"], t["stcc_desde"], t["stcc_hasta"])).fetchone()
    if choque:
        e.append(f"Se traslapa con el expediente publicado {choque['referencia']}.")
    return e

@vista("tarifas", "expedientes", "Expedientes de tarifa", filtros=[C("estado", "Estado", opciones=[("borrador", "Borrador"), ("publicada", "Publicada"), ("vencida", "Vencida"), ("sustituida", "Sustituida")])],
       fila=[("tarifas.publicar", "Validar y publicar", {"Estado": "borrador"}), ("tarifas.revisar", "Nueva revisión", {"Estado": "publicada"}),
             ("tarifas.vencer", "Dar por vencida", {"Estado": "publicada"})],
       nota="«Publicada» significa vigente en este sistema. La distribución EDI 460 requiere certificación ante Railinc.")
def expedientes(con, f):
    con.execute("UPDATE tarifa SET estado='vencida' WHERE estado='publicada' AND hasta<?", (hoy(),))
    sql, args = """SELECT t.*, o.codigo o, d.codigo d FROM tarifa t LEFT JOIN estacion o ON o.id=t.origen_id
                   LEFT JOIN estacion d ON d.id=t.destino_id""", []
    if f.get("estado"):
        sql += " WHERE t.estado=?"; args.append(f["estado"])
    return [{"_id": t["id"], "Referencia": t["referencia"], "Rev.": t["revision"], "Publica": t["scac"], "Origen": t["o"], "Destino": t["d"],
             "STCC": f"{t['stcc_desde']} – {t['stcc_hasta']}", "Condición": f"{t['condicion'] or ''} {t['condicion_valor'] or ''}".strip(),
             "Tarifa": t["importe"], "Moneda": t["moneda"], "Unidad": t["unidad"], "Desde": t["desde"], "Hasta": t["hasta"], "Estado": t["estado"]}
            for t in con.execute(sql + " ORDER BY t.referencia, t.revision DESC", args)]

@accion("tarifas", "nueva", "Nuevo expediente", "comercial", CAMPOS_TARIFA)
def nueva_tarifa(con, u, d):
    if con.execute("SELECT 1 FROM tarifa WHERE referencia=?", (d["referencia"],)).fetchone():
        raise ReglaError("La referencia ya existe: usa «Nueva revisión».")
    insertar(con, "tarifa", {**d, "estado": "borrador"})
    e = validar_tarifa(con, d)
    return {"mensaje": "Borrador guardado." + (" Por corregir: " + " ".join(e) if e else "")}

@accion("tarifas", "publicar", "Validar y publicar", "comercial", ID, oculta=True)
def publicar(con, u, d):
    t = dict(una(con, "SELECT * FROM tarifa WHERE id=?", d["id"], error="Expediente inexistente."))
    if t["estado"] != "borrador":
        raise ReglaError("Solo se publican borradores.")
    e = validar_tarifa(con, t)
    if e:
        raise ReglaError("No se puede publicar: " + " ".join(e))
    con.execute("UPDATE tarifa SET estado='sustituida' WHERE referencia=? AND estado='publicada'", (t["referencia"],))
    actualizar(con, "tarifa", t["id"], {"estado": "publicada"})

@accion("tarifas", "revisar", "Nueva revisión", "comercial",
        ID + [C("importe", "Nueva tarifa", "numero", True), C("desde", "Vigente desde", "fecha", True), C("hasta", "Vence", "fecha", True)], oculta=True)
def revisar(con, u, d):
    t = dict(una(con, "SELECT * FROM tarifa WHERE id=?", d["id"], error="Expediente inexistente."))
    rev = con.execute("SELECT MAX(revision)+1 n FROM tarifa WHERE referencia=?", (t["referencia"],)).fetchone()["n"]
    t.pop("id")
    insertar(con, "tarifa", {**t, "revision": rev, "importe": d["importe"], "desde": d["desde"], "hasta": d["hasta"], "estado": "borrador"})
    return {"mensaje": f"Revisión {rev} creada como borrador."}

@accion("tarifas", "vencer", "Dar por vencida", "comercial", ID, oculta=True)
def vencer(con, u, d):
    t = una(con, "SELECT * FROM tarifa WHERE id=?", d["id"], error="Expediente inexistente.")
    if t["estado"] != "publicada":
        raise ReglaError("Solo vence una tarifa publicada.")
    actualizar(con, "tarifa", t["id"], {"estado": "vencida"})

@accion("tarifas", "consultar", "Consultar tarifa aplicable", "ver",
        [C("origen_id", "Origen", "entero", True, "estaciones"), C("destino_id", "Destino", "entero", True, "estaciones"),
         C("stcc", "STCC", req=True), C("fecha", "Fecha de embarque", "fecha")])
def consultar(con, u, d):
    f = d["fecha"] or hoy()
    r = filas(con, """SELECT * FROM tarifa WHERE estado IN ('publicada','vencida') AND origen_id=? AND destino_id=?
        AND ? BETWEEN stcc_desde AND stcc_hasta AND ? BETWEEN desde AND hasta""", d["origen_id"], d["destino_id"], d["stcc"], f)
    if not r:
        return {"mensaje": "No hay tarifa vigente para esos datos."}
    return {"mensaje": " | ".join(f"{t['referencia']} rev.{t['revision']}: {t['importe']:,.2f} {t['moneda']} por {t['unidad']}"
                                  + (f" (condición {t['condicion']} {t['condicion_valor'] or ''})" if t["condicion"] else "") for t in r)}
