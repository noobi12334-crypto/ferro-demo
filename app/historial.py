"""Historial de un carro: una sola línea de tiempo con movimientos, cargas, retenciones, trenes, guías y cargos."""
from datetime import datetime, timezone
from .nucleo import C, filas, vista
from .patio import buscar_carro, retenciones_activas

HECHOS = {"alta": "Dado de alta", "traslado": "Movido de vía", "colocacion": "Colocado con el cliente", "liberacion": "Liberado por el cliente",
          "carga": "Cargado", "descarga": "Descargado", "anulacion_carga": "Se anuló la carga", "mal_orden": "Marcado en mal orden",
          "mo_liberado": "Reparado (sale de mal orden)", "inspeccion": "Inspeccionado", "intercambio_entrada": "Llegó en tren",
          "intercambio_salida": "Salió en tren", "correccion": "Corrección de inventario", "pesaje": "Pesado en báscula"}
ESTADOS = {"programado": "programado, falta confirmar", "simulado": "solo simulado, no cambia nada"}

def _fecha(x):
    return (x or "")[:16].replace("T", " ")

def _separar(texto):
    """«DEMO 1003», «demo1003» o «DEMO-1003» -> ('DEMO', '1003')."""
    plano = "".join(ch for ch in (texto or "").upper() if ch.isalnum())
    letras = "".join(ch for ch in plano if ch.isalpha())
    numero = plano[len(letras):]
    return (letras, numero) if letras and numero.isdigit() and plano.startswith(letras) else (None, None)

def linea_de_tiempo(con, c):
    """Lista de hechos del carro, del más reciente al más antiguo. Cada uno: fecha, qué pasó, dónde, detalle y quién."""
    via = lambda i: con.execute("""SELECT v.codigo, e.codigo est FROM via v JOIN estacion e ON e.id=v.estacion_id WHERE v.id=?""",
                                (i or 0,)).fetchone()
    lugar = lambda v: f"{v['est']} · vía {v['codigo']}" if v else ""
    out = []
    for m in filas(con, """SELECT m.*, cl.codigo cli FROM movimiento m LEFT JOIN cliente cl ON cl.id=m.cliente_id
                           WHERE m.carro_id=? AND m.estado<>'cancelado'""", c["id"]):
        o, d = via(m["origen_id"]), via(m["destino_id"])
        donde = (f"{lugar(o)} → {lugar(d)}" if o and d and o["codigo"] != d["codigo"] else lugar(d or o)) or (m["ferrocarril"] or "")
        detalle = [ESTADOS.get(m["estado"], ""), f"cliente {m['cli']}" if m["cli"] else "", m["nota"] or ""]
        if m["tipo"] in ("intercambio_entrada", "intercambio_salida") and m["ferrocarril"]:
            detalle.append(("de " if m["tipo"] == "intercambio_entrada" else "entregado a ") + m["ferrocarril"])
        out.append({"fecha": m["fecha_evento"], "que": HECHOS.get(m["tipo"], m["tipo"].replace("_", " ").capitalize()), "donde": donde,
                    "detalle": detalle, "quien": m["confirmado_por"] or m["creado_por"], "tipo": "movimiento"})
    for r in filas(con, """SELECT r.*, t.nombre FROM retencion r LEFT JOIN tipo_retencion t ON t.codigo=r.tipo WHERE r.carro_id=?""", c["id"]):
        nombre = r["nombre"] or r["tipo"]
        out.append({"fecha": r["creada_en"], "que": f"Retenido: {nombre}", "donde": "", "detalle": [r["motivo"]], "quien": "", "tipo": "retencion"})
        if r["liberada_en"]:
            out.append({"fecha": r["liberada_en"], "que": f"Se liberó la retención: {nombre}", "donde": "", "detalle": [r["nota"] or ""],
                        "quien": r["liberada_por"] or "", "tipo": "retencion"})
    for t in filas(con, """SELECT t.*, x.secuencia, e.codigo est FROM tren_carro x JOIN tren t ON t.id=x.tren_id
                           LEFT JOIN estacion e ON e.id=t.estacion_id WHERE x.inicial=? AND CAST(x.numero AS INTEGER)=CAST(? AS INTEGER)""",
                   c["inicial"], c["numero"]):
        que = ("Puesto en el tren de salida " if t["direccion"] == "salida" else "Anunciado en el tren de llegada ") + t["identificacion"]
        out.append({"fecha": t["creado_en"], "que": que, "donde": t["est"] or "",
                    "detalle": [f"tren #{t['id']}, posición {t['secuencia']}", f"tren {t['estado'].replace('_', ' ')}"], "quien": "", "tipo": "tren"})
    for g in filas(con, """SELECT g.*, o.codigo o, d.codigo d, m.descripcion merc FROM guia g LEFT JOIN estacion o ON o.id=g.origen_id
                           LEFT JOIN estacion d ON d.id=g.destino_id LEFT JOIN mercancia m ON m.stcc=g.stcc
                           WHERE g.inicial=? AND CAST(g.numero_carro AS INTEGER)=CAST(? AS INTEGER)""", c["inicial"], c["numero"]):
        out.append({"fecha": g["creado_en"], "que": f"Guía {g['numero']}", "donde": f"{g['o'] or '?'} → {g['d'] or '?'}",
                    "detalle": [g["merc"] or g["stcc"] or ("vacío" if not g["cargado"] else ""), f"{g['peso_kg']} kg" if g["peso_kg"] else "",
                                f"guía {g['estado'].replace('_', ' ')}"], "quien": "", "tipo": "guia"})
    for k in filas(con, """SELECT a.*, cl.codigo cli FROM cargo_aplicado a LEFT JOIN cliente cl ON cl.id=a.cliente_id WHERE a.carro_id=?""", c["id"]):
        out.append({"fecha": k["fecha"], "que": f"Cargo {k['codigo']}", "donde": "", "detalle": [f"{k['importe']:,.2f}", f"cliente {k['cli']}" if k["cli"] else ""],
                    "quien": "", "tipo": "cargo"})
    out.sort(key=lambda x: (x["fecha"] or ""), reverse=True)
    for x in out:
        x["detalle"] = " · ".join(p for p in x["detalle"] if p)
    return out

def resumen_carro(con, c):
    v = con.execute("""SELECT v.codigo, e.codigo est FROM via v JOIN estacion e ON e.id=v.estacion_id WHERE v.id=?""", (c["via_id"] or 0,)).fetchone()
    donde = f"{v['est']} · vía {v['codigo']}" if c["en_linea"] and v else ("fuera de la red" if not c["en_linea"] else "sin vía")
    estado = ("Mal orden" if c["mal_orden"] else "Cargado" if c["cargado"] else "Vacío")
    ret = retenciones_activas(con, c["id"])
    dias = ""
    try:
        dias = round((datetime.now(timezone.utc) - datetime.fromisoformat(c["llegada"])).total_seconds() / 86400, 1) if c["en_linea"] else ""
    except (TypeError, ValueError):
        pass
    return [("Equipo", f"{c['inicial']} {c['numero']}"), ("Dónde está", donde), ("Estado", estado),
            ("Retenciones activas", ", ".join(r["nombre"] or r["tipo"] for r in ret) or "ninguna")] + ([("Días en la red", dias)] if dias != "" else [])

@vista("patio", "historial", "Historial de un carro", filtros=[C("equipo", "Equipo (inicial y número, ej. DEMO 1003)")],
       nota="Todo lo que le ha pasado a un carro, del hecho más reciente al más antiguo: movimientos, cargas, retenciones, "
            "trenes, guías y cargos. Escribe arriba la inicial y el número.")
def historial(con, f):
    inicial, numero = _separar(f.get("equipo"))
    if not inicial:
        return {"filas": [], "resumen": [("Escribe la inicial y el número del carro", "↑")]}
    c = buscar_carro(con, inicial, numero)
    if not c:
        return {"filas": [], "resumen": [("No encontré ese carro", f"{inicial} {numero}")]}
    return {"filas": [{"Fecha": _fecha(x["fecha"]), "Qué pasó": x["que"], "Dónde": x["donde"], "Detalle": x["detalle"], "Registró": x["quien"]}
                      for x in linea_de_tiempo(con, c)],
            "resumen": resumen_carro(con, c)}
