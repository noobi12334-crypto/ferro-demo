"""Automatización: tablas de reglas. Gana la primera regla activa que coincide, en orden numérico."""
import json
from .nucleo import C, ReglaError, accion, actualizar, ahora, anotar_borrado, insertar, si, una, vista

TABLAS = [("edi_entrante", "EDI de llegada (guías 417)"), ("intercambio", "Recibo en intercambio"),
          ("movimiento", "Movimiento confirmado"), ("estacion", "Llegada a otra estación"), ("distribucion", "Distribución de carros vacíos")]
CRITERIOS = [("stcc_prefijo", "STCC que empieza con"), ("inicial", "Inicial del equipo"), ("tipo_carro", "Tipo de carro"),
             ("carga", "Cargado (L) o vacío (E)"), ("consignatario", "Código del consignatario"), ("destino", "Código de estación destino"),
             ("tipo_via", "Tipo de la vía donde está")]
APLICAR = [("block_to", "Entregar a"), ("switch_to", "Dejar en"), ("retencion", "Colocar en cola (código)"),
           ("cargo", "Aplicar cargo (código)"), ("inspeccion", "Marcar inspección (1)"), ("pedido", "Asignar a pedido abierto (1)")]

def contexto(con, carro_id=None, guia=None):
    """Datos contra los que se comparan los criterios."""
    ctx, carro = {}, None
    if carro_id:
        carro = con.execute("""SELECT c.*, v.tipo tipo_via FROM carro c LEFT JOIN via v ON v.id=c.via_id WHERE c.id=?""", (carro_id,)).fetchone()
        ctx.update(inicial=carro["inicial"], tipo_carro=carro["tipo"], carga="L" if carro["cargado"] else "E", tipo_via=carro["tipo_via"] or "")
        if guia is None:
            guia = con.execute("""SELECT * FROM guia WHERE inicial=? AND numero_carro=? AND estado IN ('activa','emitida','recibida_edi')
                                  ORDER BY id DESC""", (carro["inicial"], carro["numero"])).fetchone()
    if guia:
        g = dict(guia)
        ctx["stcc_prefijo"] = g.get("stcc") or ""
        ctx.setdefault("inicial", g.get("inicial"))
        ctx.setdefault("carga", "L" if g.get("cargado") else "E")
        for campo, tabla, col in (("consignatario", "cliente", "consignatario_id"), ("destino", "estacion", "destino_id")):
            r = con.execute(f"SELECT codigo FROM {tabla} WHERE id=?", (g.get(col),)).fetchone()
            ctx[campo] = r["codigo"] if r else ""
    return ctx, carro, guia

def primera(con, tabla, ctx):
    for r in con.execute("SELECT * FROM regla WHERE tabla=? AND activa=1 ORDER BY orden, id", (tabla,)):
        crit = json.loads(r["criterios"])
        if all((str(ctx.get(k) or "").startswith(v) if k == "stcc_prefijo" else str(ctx.get(k) or "").upper() == v.upper())
               for k, v in crit.items()):
            return r
    return None

def aplicar(con, usuario, tabla, carro_id=None, guia_id=None):
    """Aplica la primera regla que coincide y devuelve la descripción de lo hecho."""
    from .patio import retener
    guia = con.execute("SELECT * FROM guia WHERE id=?", (guia_id,)).fetchone() if guia_id else None
    ctx, carro, guia = contexto(con, carro_id, guia)
    r = primera(con, tabla, ctx)
    if not r:
        return []
    a, hechos = json.loads(r["aplicar"]), []
    for campo in ("block_to", "switch_to"):
        if a.get(campo):
            if carro:
                actualizar(con, "carro", carro["id"], {campo: a[campo]})
            if guia:
                actualizar(con, "guia", guia["id"], {campo: a[campo]})
            hechos.append(f"{campo.replace('_', ' ')} = {a[campo]}")
    if a.get("retencion") and carro:
        retener(con, a["retencion"], carro["id"], motivo=f"Regla: {r['descripcion']}")
        hechos.append("retención " + a["retencion"])
    if a.get("inspeccion") and carro:
        actualizar(con, "carro", carro["id"], {"inspeccion_pendiente": 1})
        hechos.append("marcado para inspección")
    if a.get("cargo") and carro:
        cg = con.execute("SELECT * FROM cargo WHERE codigo=?", (a["cargo"],)).fetchone()
        if cg:
            insertar(con, "cargo_aplicado", {"codigo": cg["codigo"], "carro_id": carro["id"], "cliente_id": guia["pagador_id"] if guia else None,
                                             "importe": cg["importe"], "fecha": ahora()[:10], "origen": "regla " + str(r["id"])})
            hechos.append("cargo " + cg["codigo"])
    if a.get("pedido") and carro and not carro["cargado"] and not carro["mal_orden"]:
        from .comercial import asignar_automatico
        p = asignar_automatico(con, carro)
        if p:
            hechos.append(f"asignado al pedido #{p}")
    if hechos:
        con.execute("UPDATE regla SET usos=usos+1 WHERE id=?", (r["id"],))
    return [f"{carro['inicial'] + ' ' + carro['numero'] + ': ' if carro else ''}{h}" for h in hechos]

def _texto(d):
    nombres = dict(CRITERIOS + APLICAR)
    return "; ".join(f"{nombres.get(k, k)}: {v}" for k, v in json.loads(d).items())

@vista("automatizacion", "reglas", "Tablas de reglas", filtros=[C("tabla", "Tabla", opciones=TABLAS)],
       fila=[("automatizacion.activar", "Activar / pausar"), ("automatizacion.borrar", "Borrar")],
       nota="Las reglas específicas van antes que las generales: gana la primera que coincide.")
def reglas_vista(con, f):
    sql, args = "SELECT * FROM regla", []
    if f.get("tabla"):
        sql += " WHERE tabla=?"; args.append(f["tabla"])
    return [{"_id": r["id"], "Tabla": dict(TABLAS).get(r["tabla"], r["tabla"]), "Orden": r["orden"], "Descripción": r["descripcion"],
             "Si coincide": _texto(r["criterios"]), "Entonces": _texto(r["aplicar"]), "Activa": si(r["activa"]), "Usos": r["usos"]}
            for r in con.execute(sql + " ORDER BY tabla, orden", args)]

@accion("automatizacion", "nueva", "Nueva regla", "automatizar",
        [C("tabla", "Tabla", req=True, opciones=TABLAS), C("orden", "Orden", "entero", True), C("descripcion", "Descripción", req=True)]
        + [C("si_" + k, "SI · " + t) for k, t in CRITERIOS] + [C("hacer_" + k, "ENTONCES · " + t) for k, t in APLICAR])
def nueva(con, u, d):
    crit = {k: d["si_" + k] for k, _ in CRITERIOS if d["si_" + k]}
    apl = {k: d["hacer_" + k] for k, _ in APLICAR if d["hacer_" + k]}
    if not crit or not apl:
        raise ReglaError("La regla necesita al menos un criterio y una instrucción.", 400)
    if "retencion" in apl:
        una(con, "SELECT 1 FROM tipo_retencion WHERE codigo=?", apl["retencion"], error="La cola indicada no existe en el catálogo.")
    if "cargo" in apl:
        una(con, "SELECT 1 FROM cargo WHERE codigo=?", apl["cargo"], error="El cargo indicado no existe en el catálogo.")
    insertar(con, "regla", {"tabla": d["tabla"], "orden": d["orden"], "descripcion": d["descripcion"],
                            "criterios": json.dumps(crit, ensure_ascii=False), "aplicar": json.dumps(apl, ensure_ascii=False)})

ID = [C("id", "Registro", "entero", True, valor="oculto")]

@accion("automatizacion", "activar", "Activar o pausar regla", "automatizar", ID, oculta=True)
def activar(con, u, d):
    r = una(con, "SELECT * FROM regla WHERE id=?", d["id"], error="Regla inexistente.")
    actualizar(con, "regla", r["id"], {"activa": 0 if r["activa"] else 1})

@accion("automatizacion", "borrar", "Borrar regla", "automatizar", ID + [C("motivo", "Motivo", req=True)], oculta=True)
def borrar(con, u, d):
    r = una(con, "SELECT * FROM regla WHERE id=?", d["id"], error="Regla inexistente.")
    anotar_borrado(con, u, "regla", d["motivo"], dict(r))
    con.execute("DELETE FROM regla WHERE id=?", (r["id"],))

@accion("automatizacion", "probar", "Probar qué regla aplicaría (no cambia nada)", "ver",
        [C("tabla", "Tabla", req=True, opciones=TABLAS), C("carro_id", "Carro", "entero", True, "carros")])
def probar(con, u, d):
    from .patio import carro_por_id
    carro_por_id(con, d["carro_id"])
    ctx, _, _ = contexto(con, d["carro_id"])
    r = primera(con, d["tabla"], ctx)
    return {"mensaje": f"Aplicaría la regla {r['orden']} «{r['descripcion']}»: {_texto(r['aplicar'])}" if r else "Ninguna regla activa coincide."}
