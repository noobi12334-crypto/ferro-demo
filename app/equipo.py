"""Datos completos de cada carro en línea, para la lista con columnas, el resumen con gráfica y el portapapeles.

Solo lee. Todo sale de la base local: carro, vía, guía activa, mercancía, retenciones, movimientos y trenes.
"""
from datetime import datetime, timezone

from . import peligrosos
from .patio import _estadia_horas, guia_activa, retenciones_activas

# (clave, título, visible por omisión)
COLUMNAS = [
    ("equipo", "Equipo", True), ("tipo", "Tipo", True), ("aar", "AAR", False), ("estacion", "Estación", True), ("via", "Vía", True),
    ("pos", "Pos.", True), ("le", "L/V", True), ("estado", "Estado", True), ("mercancia", "Mercancía", True), ("stcc", "STCC", False),
    ("peligro", "Peligro", False), ("clase", "Clase peligro", False), ("tara_t", "Tara (t)", False), ("carga_t", "Carga (t)", False),
    ("bruto_t", "Bruto (t)", True), ("longitud_m", "Largo (m)", False), ("guia", "Guía", False), ("guia_fecha", "Fecha guía", False),
    ("remitente", "Remitente", False), ("consignatario", "Consignatario", True), ("destino", "Destino", True),
    ("entregar_a", "Entregar a", False), ("dejar_en", "Dejar en", False), ("retenciones", "Retenciones", False),
    ("estadia_dias", "Estadía (días)", True), ("ultimo_mov", "Último movimiento", False), ("tren", "Tren", False),
    ("tipo_via", "Tipo de vía", False),
]

def _estado(c, ret, en_tren):
    if c["mal_orden"]:
        return "Mal orden"
    if ret or (c["restriccion"] or ""):
        return "Restringido"
    if c["inspeccion_pendiente"]:
        return "Inspección pendiente"
    if en_tren:
        return "En tren"
    if c["almacenado"]:
        return "Almacenado"
    return "Cargado" if c["cargado"] else "Disponible"

def _local(iso):
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(str(iso).replace(" ", "T"))
    except ValueError:
        return str(iso)[:16]
    return (d.astimezone() if d.tzinfo else d).strftime("%Y-%m-%d %H:%M")

def carros(con, estacion=None, ids=None):
    sql = """SELECT c.*, v.codigo via_cod, v.tipo via_tipo, e.codigo est, e.id est_id FROM carro c JOIN via v ON v.id=c.via_id
             JOIN estacion e ON e.id=v.estacion_id WHERE c.en_linea=1"""
    args = []
    if estacion:
        sql += " AND e.id=?"; args.append(estacion)
    if ids is not None:
        ids = [int(i) for i in ids][:500] or [0]
        sql += f" AND c.id IN ({','.join('?' * len(ids))})"; args += ids
    trenes = {(r["inicial"], r["numero"]): r["identificacion"] for r in con.execute(
        """SELECT x.inicial, x.numero, t.identificacion FROM tren_carro x JOIN tren t ON t.id=x.tren_id
           WHERE t.estado IN ('en_formación','anticipado')""")}
    ultimos = {r[0]: r[1] for r in con.execute(
        "SELECT carro_id, MAX(COALESCE(confirmado_en, fecha_evento)) FROM movimiento WHERE estado='confirmado' GROUP BY carro_id")}
    out = []
    for c in con.execute(sql + " ORDER BY e.codigo, v.codigo, c.posicion", args).fetchall():
        ret = [r["nombre"] or r["tipo"] for r in retenciones_activas(con, c["id"])]
        g = guia_activa(con, c)
        pel = peligrosos.peligro_de(con, g["stcc"]) if g and c["cargado"] else None
        carga = (g["peso_kg"] or 0) if (g and c["cargado"]) else 0
        h = _estadia_horas(c["llegada"])
        en_tren = trenes.get((c["inicial"], c["numero"]), "")
        out.append({
            "id": c["id"], "equipo": f"{c['inicial']} {c['numero']}", "tipo": c["tipo"], "aar": c["tipo_aar"] or "",
            "estacion": c["est"], "estacion_id": c["est_id"], "via": c["via_cod"], "via_id": c["via_id"], "tipo_via": c["via_tipo"],
            "pos": c["posicion"], "le": "Cargado" if c["cargado"] else "Vacío",
            "estado": _estado(c, ret, en_tren), "mercancia": ((g["merc_desc"] or g["stcc"] or "") if g and c["cargado"] else ""),
            "stcc": (g["stcc"] or "") if g and c["cargado"] else "", "peligro": peligrosos.etiqueta(pel) or "",
            "clase": (pel["clase"] or "") if pel else "", "tara_t": round((c["tara_kg"] or 0) / 1000, 1),
            "carga_t": round(carga / 1000, 1), "bruto_t": round(((c["tara_kg"] or 0) + carga) / 1000, 1),
            "longitud_m": c["longitud_m"], "guia": g["numero"] if g else "", "guia_fecha": (g["fecha"] or "")[:10] if g else "",
            "remitente": (g["rem"] or "") if g else "", "consignatario": (g["cons"] or "") if g else "",
            "destino": (g["dest_cod"] or "") if g else "", "entregar_a": c["block_to"] or "", "dejar_en": c["switch_to"] or "",
            "retenciones": ", ".join(ret), "estadia_dias": round(h / 24, 1) if h is not None else None,
            "ultimo_mov": _local(ultimos.get(c["id"])), "tren": en_tren,
        })
    return out

def datos(con, estacion=None):
    vias = [dict(r) for r in con.execute(
        """SELECT v.id, v.codigo, v.nombre, v.tipo, v.longitud_m, e.id estacion_id, e.codigo estacion FROM via v
           JOIN estacion e ON e.id=v.estacion_id WHERE (? IS NULL OR e.id=?) ORDER BY e.codigo, v.codigo""", (estacion, estacion))]
    return {"columnas": [{"id": k, "titulo": t, "visible": v} for k, t, v in COLUMNAS], "carros": carros(con, estacion), "vias": vias,
            "estaciones": [dict(r) for r in con.execute(
                "SELECT id, codigo, nombre FROM estacion WHERE id IN (SELECT estacion_id FROM via) ORDER BY codigo")],
            "generado": datetime.now(timezone.utc).astimezone().strftime("%d/%m/%Y %H:%M")}
