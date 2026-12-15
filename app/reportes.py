"""Reportes de operación. Todos se pueden exportar a CSV (Excel) e imprimir."""
from datetime import datetime, timezone
from .nucleo import C, filas, hoy, si, vista
from .patio import avisos_de

def _horas(desde):
    if not desde:
        return ""
    d = datetime.fromisoformat(desde if "T" in desde else desde + "T00:00:00+00:00")
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return max(0, int((datetime.now(timezone.utc) - d).total_seconds() // 3600))

BASE = """SELECT c.*, v.codigo via, v.nombre vnom, e.codigo est FROM carro c JOIN via v ON v.id=c.via_id
          JOIN estacion e ON e.id=v.estacion_id WHERE c.en_linea=1"""
ORDEN = " ORDER BY e.codigo, v.codigo, c.posicion"
EST = C("estacion", "Estación", "entero", opciones="estaciones")

def _carros(con, f):
    sql, args = BASE, []
    if f.get("estacion"):
        sql += " AND e.id=?"; args.append(f["estacion"])
    return filas(con, sql + ORDEN, *args)

@vista("reportes", "matutino", "Informe matutino")
def matutino(con, f):
    n = lambda sql: con.execute(sql).fetchone()[0]
    datos = [("Carros en línea", n("SELECT COUNT(*) FROM carro WHERE en_linea=1")), ("Cargados", n("SELECT COUNT(*) FROM carro WHERE en_linea=1 AND cargado=1")),
        ("Vacíos", n("SELECT COUNT(*) FROM carro WHERE en_linea=1 AND cargado=0")), ("En mal orden", n("SELECT COUNT(*) FROM carro WHERE en_linea=1 AND mal_orden=1")),
        ("Retenciones activas", n("SELECT COUNT(*) FROM retencion WHERE liberada_en IS NULL")),
        ("Consists anticipados", n("SELECT COUNT(*) FROM tren WHERE estado='anticipado'")), ("Trenes en formación", n("SELECT COUNT(*) FROM tren WHERE estado='en_formación'")),
        ("Movimientos programados sin confirmar", n("SELECT COUNT(*) FROM movimiento WHERE estado='programado'")),
        ("Pedidos de carros abiertos", n("SELECT COUNT(*) FROM pedido WHERE estado='abierto'")),
        ("Guías con pendientes", n("SELECT COUNT(*) FROM guia WHERE estado IN ('borrador','recibida_edi') AND errores<>'[]'")),
        ("Mensajes EDI con errores", n("SELECT COUNT(*) FROM mensaje_edi WHERE estado='con_errores'")),
        ("Unidades intermodales en tierra", n("SELECT COUNT(*) FROM unidad WHERE estado='en_tierra'"))]
    return [{"Indicador": k, "Valor": v} for k, v in datos]

@vista("reportes", "maniobras", "Lista de maniobras", filtros=[EST])
def maniobras(con, f):
    return [{"Estación": c["est"], "Vía": c["via"], "Pos.": c["posicion"], "Equipo": f"{c['inicial']} {c['numero']}", "Tipo": c["tipo"],
             "L/V": "L" if c["cargado"] else "V", "Entregar a": c["block_to"] or "", "Dejar en": c["switch_to"] or "",
             "Avisos": avisos_de(con, c).replace(" Avisos: ", ""), "Hecho": ""} for c in _carros(con, f)]

@vista("reportes", "vias", "Carros por estación y vía", filtros=[EST])
def por_via(con, f):
    out = []
    for v in filas(con, "SELECT v.*, e.codigo est, e.id eid FROM via v JOIN estacion e ON e.id=v.estacion_id ORDER BY e.codigo, v.codigo"):
        if f.get("estacion") and v["eid"] != f["estacion"]:
            continue
        cs = filas(con, "SELECT * FROM carro WHERE via_id=? AND en_linea=1", v["id"])
        oc = sum(c["longitud_m"] for c in cs)
        out.append({"Estación": v["est"], "Vía": v["codigo"], "Nombre": v["nombre"], "Carros": len(cs), "Cargados": sum(c["cargado"] for c in cs),
                    "Vacíos": sum(not c["cargado"] for c in cs), "Ocupado m": round(oc, 1), "Capacidad m": v["longitud_m"],
                    "Ocupación %": round(100 * oc / v["longitud_m"])})
    return out

@vista("reportes", "tipos", "Resumen por tipo de carro", filtros=[EST])
def por_tipo(con, f):
    r = {}
    for c in _carros(con, f):
        x = r.setdefault((c["est"], c["tipo"]), {"Estación": c["est"], "Tipo": c["tipo"], "Carros": 0, "Cargados": 0, "Vacíos": 0, "Mal orden": 0})
        x["Carros"] += 1; x["Cargados" if c["cargado"] else "Vacíos"] += 1; x["Mal orden"] += c["mal_orden"]
    return list(r.values())

@vista("reportes", "permanencia", "Permanencia y horas sin movimiento", filtros=[EST])
def permanencia(con, f):
    out = []
    for c in _carros(con, f):
        u = con.execute("SELECT MAX(fecha_evento) f FROM movimiento WHERE carro_id=? AND estado='confirmado' AND tipo NOT IN ('correccion','inspeccion')", (c["id"],)).fetchone()["f"]
        h = _horas(c["llegada"])
        out.append({"Equipo": f"{c['inicial']} {c['numero']}", "Estación": c["est"], "Vía": c["via"], "Llegada": (c["llegada"] or "")[:10],
                    "Días en línea": h // 24 if h != "" else "", "Horas sin movimiento": _horas(u or c["llegada"])})
    return sorted(out, key=lambda r: -(r["Horas sin movimiento"] or 0))

RANGO = [C("desde", "Desde", "fecha"), C("hasta", "Hasta", "fecha")]

@vista("reportes", "intercambios", "Resumen de intercambios", filtros=RANGO)
def intercambios(con, f):
    return [{"Fecha": r["d"], "Ferrocarril": r["ferrocarril"], "Recibidos": r["e"], "Entregados": r["s"]} for r in con.execute(
        """SELECT substr(fecha_evento,1,10) d, ferrocarril, SUM(tipo='intercambio_entrada') e, SUM(tipo='intercambio_salida') s FROM movimiento
           WHERE tipo IN ('intercambio_entrada','intercambio_salida') AND substr(fecha_evento,1,10) BETWEEN ? AND ?
           GROUP BY d, ferrocarril ORDER BY d DESC""", (f.get("desde") or "0000-01-01", f.get("hasta") or hoy()))]

@vista("reportes", "puente", "Tiempo entre recibo y entrega")
def puente(con, f):
    out = []
    for s in con.execute("""SELECT m.*, c.inicial, c.numero FROM movimiento m JOIN carro c ON c.id=m.carro_id WHERE m.tipo='intercambio_salida' ORDER BY m.id DESC LIMIT 300"""):
        e = con.execute("SELECT * FROM movimiento WHERE carro_id=? AND tipo='intercambio_entrada' AND id<? ORDER BY id DESC LIMIT 1", (s["carro_id"], s["id"])).fetchone()
        if e:
            h = (datetime.fromisoformat(s["fecha_evento"]) - datetime.fromisoformat(e["fecha_evento"])).total_seconds() / 3600
            out.append({"Equipo": f"{s['inicial']} {s['numero']}", "Recibido": e["fecha_evento"][:16].replace("T", " "), "De": e["ferrocarril"],
                        "Entregado": s["fecha_evento"][:16].replace("T", " "), "A": s["ferrocarril"], "Horas": round(h, 1)})
    return out

@vista("reportes", "mal_orden", "Mal orden y liberaciones")
def mal_orden(con, f):
    out = []
    for m in con.execute("""SELECT m.*, c.inicial, c.numero FROM movimiento m JOIN carro c ON c.id=m.carro_id WHERE m.tipo='mal_orden' ORDER BY m.id DESC"""):
        fin = con.execute("SELECT * FROM movimiento WHERE carro_id=? AND tipo='mo_liberado' AND id>? ORDER BY id LIMIT 1", (m["carro_id"], m["id"])).fetchone()
        out.append({"Equipo": f"{m['inicial']} {m['numero']}", "Desde": m["fecha_evento"][:16].replace("T", " "), "Defecto": m["nota"] or "",
                    "Liberado": fin["fecha_evento"][:16].replace("T", " ") if fin else "", "Reparación": (fin["nota"] if fin else "") or ""})
    return out

@vista("reportes", "peligrosos", "Materiales peligrosos en línea", filtros=[EST])
def peligrosos(con, f):
    out = []
    for c in _carros(con, f):
        g = con.execute("""SELECT g.numero, m.* FROM guia g JOIN mercancia m ON m.stcc=g.stcc WHERE m.peligrosa=1 AND g.inicial=?
                           AND g.numero_carro=? AND g.estado IN ('activa','emitida','recibida_edi')""", (c["inicial"], c["numero"])).fetchone()
        if g:
            out.append({"Estación": c["est"], "Vía": c["via"], "Pos.": c["posicion"], "Equipo": f"{c['inicial']} {c['numero']}",
                        "STCC": g["stcc"], "ONU": f"UN{g['onu']}" if g["onu"] else "FALTA", "Mercancía": g["nombre_envio"] or g["descripcion"],
                        "Clase": g["clase"] or "FALTA", "Guía GRE": g["gre"] or "", "Guía": g["numero"]})
    return out

@vista("reportes", "trafico", "Guías por origen y destino", filtros=RANGO)
def trafico(con, f):
    return [{"Origen": r["o"] or "sin dato", "Destino": r["d"] or "sin dato", "STCC": r["stcc"] or "", "Guías": r["n"], "Toneladas": round((r["p"] or 0) / 1000, 1)}
            for r in con.execute("""SELECT o.codigo o, d.codigo d, g.stcc, COUNT(*) n, SUM(g.peso_kg) p FROM guia g
                LEFT JOIN estacion o ON o.id=g.origen_id LEFT JOIN estacion d ON d.id=g.destino_id
                WHERE g.estado<>'anulada' AND g.estado<>'borrador' AND g.fecha BETWEEN ? AND ? GROUP BY o.codigo, d.codigo, g.stcc ORDER BY n DESC""",
                (f.get("desde") or "0000-01-01", f.get("hasta") or "9999-12-31"))]
