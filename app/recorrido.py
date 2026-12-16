"""Recorrido de los trenes por estaciones: itinerario programado contra horas reales de llegada y salida.

El itinerario lo captura el usuario (no hay conexión con un sistema de despacho). Las horas programadas se calculan con
la distancia capturada en Catálogos → Distancias y la velocidad media indicada; si falta una distancia, la hora queda vacía
y se dice. Horas en texto local «AAAA-MM-DD HH:MM», como la ETA del tren.
"""
from datetime import datetime, timedelta

from .nucleo import C, ReglaError, accion, filas, insertar, parametro, una

FMT = "%Y-%m-%d %H:%M"
ID = [C("id", "Tren", "entero", True, valor="oculto")]

def _hora(texto, campo="fecha"):
    if not texto:
        return None
    try:
        return datetime.fromisoformat(str(texto).strip().replace("T", " ")[:16])
    except ValueError:
        raise ReglaError(f"La {campo} no es válida. Usa el formato AAAA-MM-DD HH:MM.", 400)

def _txt(d):
    return d.strftime(FMT) if d else None

def distancia(con, a, b):
    r = con.execute("SELECT km FROM distancia WHERE (origen_id=? AND destino_id=?) OR (origen_id=? AND destino_id=?)", (a, b, b, a)).fetchone()
    return r["km"] if r else None

@accion("trenes", "itinerario", "Programar recorrido por estaciones", "mover",
        ID + [C("paradas", "Estaciones en orden (códigos separados por coma, p. ej. POX, CUN)", req=True),
              C("salida", "Salida programada del origen", "fechahora", True),
              C("velocidad", "Velocidad media (km/h)", "numero", valor=40), C("espera", "Minutos detenido en cada estación intermedia", "entero", valor=30)],
        "Reemplaza el recorrido anterior de este tren. Las horas programadas salen de las distancias capturadas.", oculta=True)
def itinerario(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["id"], error="Ese tren no existe.")
    if t["estado"] in ("anulado", "despachado", "recibido"):
        raise ReglaError("El tren ya terminó o está anulado; su recorrido no se puede reprogramar.")
    codigos = [x.strip().upper() for x in str(d["paradas"]).replace(";", ",").split(",") if x.strip()]
    if len(codigos) < 2:
        raise ReglaError("Indica al menos el origen y el destino.", 400)
    if len(codigos) > 30 or any(a == b for a, b in zip(codigos, codigos[1:])):
        raise ReglaError("La lista tiene estaciones repetidas seguidas o demasiadas estaciones.", 400)
    est = []
    for cod in codigos:
        r = con.execute("SELECT id, codigo FROM estacion WHERE codigo=?", (cod,)).fetchone()
        if not r:
            raise ReglaError(f"No existe la estación «{cod}».", 400)
        est.append(r)
    vel = float(d.get("velocidad") or 40)
    espera = int(d.get("espera") if d.get("espera") not in (None, "") else 30)
    if not 5 <= vel <= 120 or not 0 <= espera <= 24 * 60:
        raise ReglaError("La velocidad debe estar entre 5 y 120 km/h y la espera entre 0 y 1440 minutos.", 400)
    hora = _hora(d["salida"], "salida programada")
    con.execute("DELETE FROM tren_parada WHERE tren_id=?", (t["id"],))
    faltan = []
    for i, e in enumerate(est):
        llegada = salida = None
        if i == 0:
            salida = hora
        else:
            km = distancia(con, est[i - 1]["id"], e["id"])
            if km is None or hora is None:
                if km is None:
                    faltan.append(f"{est[i - 1]['codigo']}–{e['codigo']}")
                hora = None
            else:
                llegada = hora + timedelta(hours=km / vel)
                salida = llegada + timedelta(minutes=espera) if i < len(est) - 1 else None
                hora = salida
        insertar(con, "tren_parada", {"tren_id": t["id"], "orden": i + 1, "estacion_id": e["id"],
                                      "llegada_prog": _txt(llegada), "salida_prog": _txt(salida), "registrado_por": u["nombre"]})
    ultima = con.execute("SELECT llegada_prog FROM tren_parada WHERE tren_id=? ORDER BY orden DESC LIMIT 1", (t["id"],)).fetchone()[0]
    if ultima and not t["eta"]:
        con.execute("UPDATE tren SET eta=? WHERE id=?", (ultima, t["id"]))
    aviso = f" Falta la distancia {', '.join(faltan)} (Catálogos → Distancias): desde ahí no hay hora programada." if faltan else ""
    return {"mensaje": f"Recorrido de {len(est)} estaciones programado para el tren #{t['id']}." + aviso}

@accion("trenes", "paso", "Registrar llegada o salida en una estación", "confirmar",
        ID + [C("estacion", "Estación (código)", req=True),
              C("evento", "Evento", req=True, opciones=[("llegada", "Llegó"), ("salida", "Salió")]),
              C("fecha", "Hora real (vacío = ahora)", "fechahora")],
        "Hora real del paso. No autoriza circulación: eso corresponde a despacho.", oculta=True)
def paso(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["id"], error="Ese tren no existe.")
    p = con.execute("""SELECT p.* FROM tren_parada p JOIN estacion e ON e.id=p.estacion_id WHERE p.tren_id=? AND e.codigo=?
                       ORDER BY (p.llegada_real IS NOT NULL AND p.salida_real IS NOT NULL), p.orden LIMIT 1""",
                    (t["id"], str(d["estacion"]).strip().upper())).fetchone()
    if not p:
        raise ReglaError("Esa estación no está en el recorrido del tren.", 400)
    cuando = _hora(d.get("fecha")) or datetime.now().replace(second=0, microsecond=0)
    if cuando > datetime.now() + timedelta(minutes=5):
        raise ReglaError("La hora real no puede ser futura.", 400)
    anterior = con.execute("""SELECT COALESCE(salida_real, llegada_real) FROM tren_parada WHERE tren_id=? AND orden<?
                              AND COALESCE(salida_real, llegada_real) IS NOT NULL ORDER BY orden DESC LIMIT 1""", (t["id"], p["orden"])).fetchone()
    if anterior and cuando < _hora(anterior[0]):
        raise ReglaError("Esa hora es anterior al último paso registrado en una estación previa.", 400)
    if d["evento"] == "salida" and p["llegada_real"] and cuando < _hora(p["llegada_real"]):
        raise ReglaError("La salida no puede ser antes de la llegada a esa estación.", 400)
    campo = "llegada_real" if d["evento"] == "llegada" else "salida_real"
    if p["orden"] == 1 and campo == "llegada_real":
        raise ReglaError("En el origen solo se registra la salida.", 400)
    con.execute(f"UPDATE tren_parada SET {campo}=?, registrado_por=? WHERE id=?", (_txt(cuando), u["nombre"], p["id"]))
    return {"mensaje": f"{'Llegada a' if campo == 'llegada_real' else 'Salida de'} {d['estacion'].upper()} registrada a las {cuando:%H:%M}."}

def _atraso(prog, real):
    a, b = _hora(prog), _hora(real)
    return round((b - a).total_seconds() / 60) if a and b else None

def estado_recorrido(paradas, ahora=None):
    """Dónde va el tren: última estación con hora real y atraso (minutos, + = tarde) del último paso."""
    ahora = ahora or datetime.now()
    actual, atraso, evento = None, None, None
    for p in paradas:
        for campo, prog in (("llegada_real", "llegada_prog"), ("salida_real", "salida_prog")):
            if p[campo]:
                actual, evento, atraso = p, campo.split("_")[0], _atraso(p[prog], p[campo])
    siguiente = None
    if actual:
        idx = paradas.index(actual)
        siguiente = paradas[idx + 1] if evento == "salida" and idx + 1 < len(paradas) else None
    elif paradas:
        siguiente = paradas[0]
    vencido = None
    if siguiente:              # si la siguiente hora programada ya pasó y no hay registro, se avisa como posible atraso
        prog = _hora(siguiente["llegada_prog"] if actual else siguiente["salida_prog"])
        if prog and ahora > prog:
            vencido = round((ahora - prog).total_seconds() / 60)
    terminado = bool(paradas) and bool(paradas[-1]["llegada_real"])
    return {"actual": actual["codigo"] if actual else None, "evento": evento, "atraso_min": atraso,
            "siguiente": siguiente["codigo"] if siguiente and not terminado else None,
            "sin_registro_min": vencido if not terminado else None, "terminado": terminado}

def recorridos(con, estado="activos", orden="id"):
    donde = {"activos": "t.estado IN ('en_formación','anticipado')", "todos": "t.estado<>'anulado'"}.get(estado)
    if not donde:
        raise ReglaError("Filtro de estado no válido.", 400)
    orden_sql = {"id": "t.id DESC", "identificacion": "t.identificacion", "eta": "COALESCE(t.eta,'9999')"}.get(orden)
    if not orden_sql:
        raise ReglaError("Orden no válido.", 400)
    from .locomotoras import totales
    out = []
    for t in con.execute(f"""SELECT t.*, e.codigo est FROM tren t LEFT JOIN estacion e ON e.id=t.estacion_id WHERE {donde}
                             ORDER BY {orden_sql} LIMIT 100""").fetchall():
        par = filas(con, """SELECT p.*, e.codigo, e.nombre FROM tren_parada p JOIN estacion e ON e.id=p.estacion_id
                            WHERE p.tren_id=? ORDER BY p.orden""", t["id"])
        for p in par:
            p["atraso_llegada"] = _atraso(p["llegada_prog"], p["llegada_real"])
            p["atraso_salida"] = _atraso(p["salida_prog"], p["salida_real"])
        tot = totales(con, t["id"])
        carros = filas(con, """SELECT x.secuencia, x.inicial || ' ' || x.numero equipo, x.tipo_aar, x.cargado, x.stcc, x.consignatario
                               FROM tren_carro x WHERE x.tren_id=? ORDER BY x.secuencia""", t["id"])
        out.append({"id": t["id"], "identificacion": t["identificacion"], "direccion": t["direccion"], "ferrocarril": t["ferrocarril"] or "",
                    "estado": t["estado"].replace("_", " "), "estacion": t["est"] or "", "eta": t["eta"] or "",
                    "carros": tot["carros"], "toneladas": tot["toneladas_brutas"], "longitud_m": tot["longitud_m"],
                    "paradas": par, "situacion": estado_recorrido(par), "lista_carros": carros})
    return {"trenes": out, "tolerancia_min": int(parametro(con, "tolerancia_atraso_min") or 15),
            "ahora": datetime.now().strftime(FMT)}
