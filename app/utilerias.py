"""Correcciones y depuraciones. Todas exigen motivo y quedan en bitácora."""
from datetime import date, timedelta
from .nucleo import (C, ReglaError, accion, actualizar, ahora, anotar_borrado, filas, hoy, una, vista)
from .patio import buscar_carro, cabe, carro_por_id, evento, siguiente_posicion, validar_marca

MOTIVO = C("motivo", "Motivo", req=True)
APLICAR = C("aplicar", "Aplicar (sin marcar solo muestra qué cambiaría)", "casilla", valor=0)

@accion("utilerias", "corregir_equipo", "Corregir inicial o número de equipo", "utilerias",
        [C("carro_id", "Carro", "entero", True, "carros"), C("inicial", "Inicial correcta", req=True), C("numero", "Número correcto", req=True),
         C("alcance", "Guías y trenes a corregir", req=True, opciones=[("actual", "Solo la guía vigente"), ("historial", "Todo el historial")]), MOTIVO])
def corregir_equipo(con, u, d):
    c = carro_por_id(con, d["carro_id"])
    ini, num = d["inicial"].upper(), d["numero"]
    validar_marca(ini, num)
    otro = buscar_carro(con, ini, num)
    if otro and otro["id"] != c["id"]:
        raise ReglaError("Ya existe otro carro con esa identificación.")
    anotar_borrado(con, u, f"identificación anterior {c['inicial']} {c['numero']}", d["motivo"], {"inicial": c["inicial"], "numero": c["numero"]})
    actualizar(con, "carro", c["id"], {"inicial": ini, "numero": num})
    donde = "inicial=? AND numero_carro=?" + (" AND estado IN ('borrador','emitida','activa','recibida_edi')" if d["alcance"] == "actual" else "")
    n = con.execute(f"UPDATE guia SET inicial=?, numero_carro=? WHERE {donde}", (ini, num, c["inicial"], c["numero"])).rowcount
    sql = "UPDATE tren_carro SET inicial=?, numero=? WHERE inicial=? AND numero=?"
    if d["alcance"] == "actual":
        sql += " AND tren_id IN (SELECT id FROM tren WHERE estado IN ('anticipado','en_formación'))"
    con.execute(sql, (ini, num, c["inicial"], c["numero"]))
    return {"mensaje": f"Equipo corregido a {ini} {num}; {n} guías actualizadas."}

@accion("utilerias", "corregir_ubicacion", "Corregir ubicación registrada", "utilerias",
        [C("carro_id", "Carro", "entero", True, "carros"), C("destino_id", "Vía en la que está de verdad", "entero", True, "vias"), MOTIVO],
        "No es un movimiento físico: queda marcada como corrección y no cuenta para demoras ni reportes de tráfico.")
def corregir_ubicacion(con, u, d):
    c = carro_por_id(con, d["carro_id"])
    via = una(con, "SELECT * FROM via WHERE id=?", d["destino_id"], error="Vía inexistente.")
    cabe(con, c, via)
    actualizar(con, "carro", c["id"], {"via_id": via["id"], "posicion": siguiente_posicion(con, via["id"])})
    evento(con, u, c["id"], "correccion", c["via_id"], via["id"], nota=d["motivo"])

@accion("utilerias", "deshacer_carga", "Deshacer la última carga o descarga", "utilerias", [C("carro_id", "Carro", "entero", True, "carros"), MOTIVO])
def deshacer_carga(con, u, d):
    c = carro_por_id(con, d["carro_id"])
    ult = con.execute("""SELECT * FROM movimiento WHERE carro_id=? AND tipo IN ('carga','descarga','anulacion_carga') ORDER BY id DESC LIMIT 1""", (c["id"],)).fetchone()
    if not ult or ult["tipo"] == "anulacion_carga":
        raise ReglaError("No hay una carga o descarga que deshacer.")
    actualizar(con, "carro", c["id"], {"cargado": 0 if ult["tipo"] == "carga" else 1})
    if ult["tipo"] == "descarga":
        con.execute("""UPDATE guia SET estado='activa' WHERE id=(SELECT MAX(id) FROM guia WHERE inicial=? AND numero_carro=? AND estado='cerrada')""",
                    (c["inicial"], c["numero"]))
    evento(con, u, c["id"], "anulacion_carga", c["via_id"], c["via_id"], nota=d["motivo"])

@accion("utilerias", "sacar_carro", "Sacar un carro del inventario", "utilerias",
        [C("carro_id", "Carro", "entero", True, "carros"), C("conservar", "Conservar su guía como borrador", "casilla", valor=1), MOTIVO],
        "Para registros capturados por error. Una salida real se hace entregando el tren.")
def sacar_carro(con, u, d):
    c = carro_por_id(con, d["carro_id"])
    anotar_borrado(con, u, f"carro {c['inicial']} {c['numero']} retirado del inventario", d["motivo"], dict(c))
    actualizar(con, "carro", c["id"], {"en_linea": 0, "via_id": None, "posicion": None})
    con.execute("UPDATE guia SET estado=? WHERE inicial=? AND numero_carro=? AND estado IN ('activa','emitida','recibida_edi')",
                ("borrador" if d["conservar"] else "anulada", c["inicial"], c["numero"]))
    con.execute("UPDATE movimiento SET estado='cancelado' WHERE carro_id=? AND estado IN ('programado','simulado')", (c["id"],))
    con.execute("UPDATE retencion SET liberada_en=?, liberada_por=?, nota='Carro retirado' WHERE carro_id=? AND liberada_en IS NULL",
                (ahora(), u["nombre"], c["id"]))

@accion("utilerias", "fecha_grupal", "Corregir la fecha de varios hechos", "utilerias",
        [C("ids", "Números de movimiento separados por coma", req=True), C("fecha", "Fecha correcta", "fecha", True), APLICAR, MOTIVO])
def fecha_grupal(con, u, d):
    try:
        ids = sorted({int(x) for x in d["ids"].replace(" ", "").split(",") if x})
    except ValueError:
        raise ReglaError("Escribe números de movimiento separados por coma.", 400)
    if not ids or len(ids) > 100 or d["fecha"] > hoy():
        raise ReglaError("Indica de 1 a 100 movimientos y una fecha no futura.", 400)
    ms = filas(con, f"SELECT id, fecha_evento, tipo FROM movimiento WHERE estado='confirmado' AND id IN ({','.join('?' * len(ids))})", *ids)
    if len(ms) != len(ids):
        raise ReglaError("Alguno de esos movimientos no existe o no está confirmado.")
    vista_previa = "; ".join(f"#{m['id']} {m['tipo']}: {m['fecha_evento'][:10]} → {d['fecha']}" for m in ms)
    if not d["aplicar"]:
        return {"mensaje": "Vista previa (sin cambios). " + vista_previa}
    anotar_borrado(con, u, "fechas anteriores de movimientos", d["motivo"], ms)
    for m in ms:
        actualizar(con, "movimiento", m["id"], {"fecha_evento": d["fecha"] + "T12:00:00+00:00"})
    return {"mensaje": f"{len(ms)} movimientos corregidos."}

@accion("utilerias", "ferrocarril_grupal", "Corregir el ferrocarril de los intercambios de un día", "utilerias",
        [C("actual", "Ferrocarril capturado", req=True, opciones="ferrocarriles"), C("nuevo", "Ferrocarril correcto", req=True, opciones="ferrocarriles"),
         C("fecha", "Fecha del intercambio", "fecha", True), APLICAR, MOTIVO])
def ferrocarril_grupal(con, u, d):
    ms = filas(con, """SELECT id, tipo, ferrocarril FROM movimiento WHERE tipo IN ('intercambio_entrada','intercambio_salida')
        AND ferrocarril=? AND substr(fecha_evento,1,10)=?""", d["actual"], d["fecha"])
    if not ms or not d["aplicar"]:
        return {"mensaje": f"Vista previa: {len(ms)} movimientos cambiarían de {d['actual']} a {d['nuevo']}."}
    anotar_borrado(con, u, "ferrocarril anterior de intercambios", d["motivo"], ms)
    for m in ms:
        actualizar(con, "movimiento", m["id"], {"ferrocarril": d["nuevo"]})
    return {"mensaje": f"{len(ms)} intercambios corregidos."}

@accion("utilerias", "depurar_borradores", "Depurar borradores de guía sin usar", "utilerias",
        [C("dias", "Con más de cuántos días", "entero", True, valor=30), APLICAR, MOTIVO], "Los mensajes EDI no se borran.")
def depurar_borradores(con, u, d):
    if d["dias"] < 1:
        raise ReglaError("Indica al menos 1 día.", 400)
    limite = (date.fromisoformat(hoy()) - timedelta(days=d["dias"])).isoformat()
    gs = filas(con, "SELECT * FROM guia WHERE estado='borrador' AND fecha<?", limite)
    if not d["aplicar"] or not gs:
        return {"mensaje": f"Vista previa: se borrarían {len(gs)} borradores anteriores a {limite}."}
    for g in gs:
        anotar_borrado(con, u, "borrador de guía " + g["numero"], d["motivo"], g)
        con.execute("DELETE FROM guia WHERE id=?", (g["id"],))
    return {"mensaje": f"{len(gs)} borradores depurados."}

@vista("utilerias", "borrados", "Registro de borrados y correcciones", permiso="utilerias")
def borrados(con, f):
    return [{"Fecha (UTC)": r["fecha"][:16].replace("T", " "), "Usuario": r["usuario"], "Qué": r["que"], "Motivo": r["motivo"], "Valor anterior": r["datos"][:200]}
            for r in con.execute("SELECT * FROM borrado ORDER BY id DESC LIMIT 500")]
