"""Pizarras operativas: paneles para monitores de oficina y patio, pensados para leerse a distancia.

Solo leen la base; no cambian nada. Cada pizarra guardada elige sus paneles, su área (una terminal o toda la
red) y cómo se muestra: rotación, tamaño de texto, resolución, cada cuánto se actualiza y colores.
Cuando un dato no existe en la base, el panel dice «sin datos»: no se estima ni se inventa.
"""
import json
from datetime import datetime, timedelta, timezone

from . import edi, red
from .alertas import alertas
from .nucleo import C, ReglaError, accion, actualizar, filas, fuente, insertar, parametro, si, una, vista

# id -> (título, explicación corta). El orden es el de la pantalla.
PANELES = {
    "trenes_programados": ("Trenes programados", "Trenes anunciados que todavía no llegan, por hora estimada."),
    "trenes_recibidos": ("Trenes recibidos", "Trenes recibidos en las últimas 24 horas."),
    "trenes_pendientes": ("Trenes pendientes", "Trenes en formación por despachar y trenes anunciados con la hora estimada ya vencida."),
    "ocupacion": ("Ocupación de patios", "Metros de vía ocupados por carros, sobre el total de metros de vía de la terminal."),
    "turno": ("Actividades del turno", "Lo registrado desde que empezó el turno actual."),
    "movimientos": ("Movimientos programados", "Movimientos de carros programados que falta confirmar."),
    "inspeccion": ("Pendientes de inspección", "Carros en línea marcados con inspección pendiente."),
    "pesaje": ("Pendientes de pesaje", "Carros cargados en línea sin pesaje desde que llegaron."),
    "intercambios": ("Intercambios pendientes", "Trenes de otro ferrocarril por recibir o por entregar, agrupados por ferrocarril."),
    "alertas": ("Alertas operativas", "Las mismas alertas de Inicio, según el puesto de quien abre la pizarra."),
    "edi": ("Mensajes EDI", "Estado de los mensajes EDI de las últimas 24 horas y pendientes."),
    "cumplimiento": ("Indicadores de cumplimiento", "Porcentajes calculados con los registros de la base; cada uno dice su fórmula."),
}
TEXTO = {"normal": "Normal", "grande": "Grande", "muy_grande": "Muy grande"}
RESOLUCION = {"auto": "Ajustar a la pantalla", "1080": "1920 × 1080 (Full HD)", "4k": "3840 × 2160 (4K)"}
TEMA = {"institucional": "Colores institucionales (fondo oscuro)", "claro": "Fondo claro", "contraste": "Alto contraste"}
POR_PANTALLA = [("1", "1 panel"), ("2", "2 paneles"), ("3", "3 paneles"), ("4", "4 paneles"), ("6", "6 paneles")]
MAX_FILAS = 25                  # por panel; el monitor muestra las que caben y dice cuántas quedan

def _utc(**kw):
    return (datetime.now(timezone.utc) - timedelta(**kw)).isoformat(timespec="seconds")

def _local(iso):
    """Hora local corta de un registro guardado en UTC."""
    try:
        d = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso or ""
    if d.tzinfo:
        d = d.astimezone()
    return d.strftime("%d/%m %H:%M")

def horas_turno(con):
    """Horas de inicio de cada turno [(h, m), ...], del parámetro «turnos» (por defecto 06:00, 14:00 y 22:00)."""
    try:
        horas = sorted({tuple(int(x) for x in t.strip().split(":")) for t in (parametro(con, "turnos") or "06:00,14:00,22:00").split(",")})
        return [h for h in horas if len(h) == 2 and 0 <= h[0] < 24 and 0 <= h[1] < 60] or [(6, 0), (14, 0), (22, 0)]
    except ValueError:
        return [(6, 0), (14, 0), (22, 0)]

def inicio_turno(con, ahora=None):
    """Inicio del turno actual en hora local."""
    ahora = ahora or datetime.now()
    horas = horas_turno(con)
    candidatos = [ahora.replace(hour=h, minute=m, second=0, microsecond=0) - timedelta(days=d) for d in (0, 1) for h, m in horas]
    return max(c for c in candidatos if c <= ahora)

def _est(con, est):
    if not est:
        return None
    r = con.execute("SELECT codigo, nombre FROM estacion WHERE id=?", (est,)).fetchone()
    return r

def _panel(cifra=None, columnas=(), filas_=(), nivel="ok", nota="", detalle=""):
    filas_ = list(filas_)
    return {"cifra": cifra, "detalle": detalle, "nivel": nivel, "columnas": list(columnas),
            "filas": filas_[:MAX_FILAS], "mas": max(0, len(filas_) - MAX_FILAS), "nota": nota}

def _trenes(con, est, donde, args=(), orden="t.id"):
    sql = f"""SELECT t.*, e.codigo est, (SELECT COUNT(*) FROM tren_carro x WHERE x.tren_id=t.id) n
              FROM tren t LEFT JOIN estacion e ON e.id=t.estacion_id WHERE ({donde})"""
    args = list(args)
    if est:
        sql += " AND t.estacion_id=?"; args.append(est)
    return filas(con, sql + f" ORDER BY {orden}", *args)

def _eta_vencida(t, ahora_local):
    try:
        return datetime.fromisoformat(t["eta"].replace(" ", "T")) < ahora_local
    except (AttributeError, TypeError, ValueError):
        return False

def p_trenes_programados(con, est, u):
    ahora = datetime.now()
    ts = sorted((t for t in _trenes(con, est, "t.estado='anticipado'") if not _eta_vencida(t, ahora)),
                key=lambda t: t["eta"] or "9999")
    return _panel(len(ts), ["Tren", "De", "Estación", "ETA", "Carros"],
                  [[t["identificacion"], t["ferrocarril"] or "", t["est"] or "", t["eta"] or "sin ETA", t["n"]] for t in ts],
                  detalle="por llegar")

def p_trenes_recibidos(con, est, u):
    ts = _trenes(con, est, "t.estado='recibido' AND COALESCE(t.recibido_en, t.creado_en) >= ?", (_utc(hours=24),),
                 orden="COALESCE(t.recibido_en, t.creado_en) DESC")
    return _panel(len(ts), ["Tren", "De", "Estación", "Recibido", "Carros"],
                  [[t["identificacion"], t["ferrocarril"] or "", t["est"] or "", _local(t["recibido_en"]) if t["recibido_en"] else "—", t["n"]]
                   for t in ts], detalle="en 24 horas",
                  nota="«—»: recibido antes de que el programa guardara la hora de recibo.")

def p_trenes_pendientes(con, est, u):
    ahora = datetime.now()
    formacion = _trenes(con, est, "t.estado='en_formación'")
    vencidos = [t for t in _trenes(con, est, "t.estado='anticipado'") if _eta_vencida(t, ahora)]
    fs = [[t["identificacion"], "Por despachar", t["ferrocarril"] or "", t["est"] or "", t["n"]] for t in formacion] + \
         [[t["identificacion"], f"ETA vencida ({t['eta']})", t["ferrocarril"] or "", t["est"] or "", t["n"]] for t in vencidos]
    return _panel(len(fs), ["Tren", "Situación", "Ferrocarril", "Estación", "Carros"], fs,
                  nivel="aviso" if vencidos else "ok", detalle=f"{len(formacion)} en formación · {len(vencidos)} con ETA vencida")

def p_ocupacion(con, est, u):
    datos = [d for d in red.indicadores(con) if d["vias"] and (not est or d["id"] == est)]
    peor = max((d["ocupacion"] for d in datos), default=0)
    fs = [[d["codigo"], d["carros"], f"{d['ocupacion']} %", d["retenidos"], d["mal_orden"]]
          for d in sorted(datos, key=lambda d: -d["ocupacion"])]
    return _panel(f"{peor} %" if datos else None, ["Terminal", "Carros", "Ocupación", "Retenidos", "Mal orden"], fs,
                  nivel="alerta" if peor >= 90 else "aviso" if peor >= 75 else "ok",
                  detalle="la más ocupada" if len(datos) > 1 else "ocupación", nota="Aviso desde 75 %, alerta desde 90 %.")

def _turno_utc(con):
    return inicio_turno(con).astimezone(timezone.utc).isoformat(timespec="seconds")

def p_turno(con, est, u):
    desde = _turno_utc(con)
    via_est = "AND v.estacion_id=?" if est else ""
    a = [est] if est else []
    cuenta = lambda sql, *x: con.execute(sql, (*x, *a)).fetchone()[0]
    fs = [
        ["Movimientos confirmados", cuenta(f"""SELECT COUNT(*) FROM movimiento m JOIN via v ON v.id=COALESCE(m.destino_id, m.origen_id)
                                                WHERE m.estado='confirmado' AND COALESCE(m.confirmado_en, m.creado_en) >= ? {via_est}""", desde)],
        ["Trenes recibidos", cuenta(f"SELECT COUNT(*) FROM tren t WHERE t.estado='recibido' AND t.recibido_en >= ? {'AND t.estacion_id=?' if est else ''}", desde)],
        ["Trenes despachados", cuenta(f"SELECT COUNT(*) FROM tren t WHERE t.estado='despachado' AND t.despachado_en >= ? {'AND t.estacion_id=?' if est else ''}", desde)],
        ["Pesajes", cuenta(f"SELECT COUNT(*) FROM pesaje p LEFT JOIN via v ON v.id=p.via_id WHERE p.creado_en >= ? {via_est}", desde)],
        ["Inspecciones", cuenta(f"SELECT COUNT(*) FROM inspeccion i LEFT JOIN via v ON v.id=i.via_id WHERE i.creada_en >= ? {via_est}", desde)],
    ]
    if not est:
        fs.append(["Documentos emitidos", con.execute("SELECT COUNT(*) FROM documento WHERE emitido_en >= ?",
                                                     (desde,)).fetchone()[0]])
        fs.append(["Mensajes EDI", con.execute("SELECT COUNT(*) FROM mensaje_edi WHERE fecha >= ?", (desde,)).fetchone()[0]])
    return _panel(sum(f[1] for f in fs), ["Actividad", "Cantidad"], fs,
                  detalle=f"desde las {inicio_turno(con):%H:%M}", nota="Turnos según el parámetro «turnos» (por defecto 06:00, 14:00 y 22:00).")

def p_movimientos(con, est, u):
    sql = """SELECT m.*, c.inicial, c.numero, vo.codigo vo, vd.codigo vd, e.codigo est FROM movimiento m JOIN carro c ON c.id=m.carro_id
             LEFT JOIN via vo ON vo.id=m.origen_id LEFT JOIN via vd ON vd.id=m.destino_id
             LEFT JOIN estacion e ON e.id=COALESCE(vd.estacion_id, vo.estacion_id) WHERE m.estado='programado'"""
    args = []
    if est:
        sql += " AND COALESCE(vd.estacion_id, vo.estacion_id)=?"; args.append(est)
    ms = filas(con, sql + " ORDER BY m.fecha_evento, m.id", *args)
    viejo = _utc(hours=12)
    return _panel(len(ms), ["Equipo", "Tipo", "De", "A", "Estación", "Para"],
                  [[f"{m['inicial']} {m['numero']}", m["tipo"].replace("_", " "), m["vo"] or "", m["vd"] or "", m["est"] or "",
                    _local(m["fecha_evento"])] for m in ms],
                  nivel="aviso" if any(m["creado_en"] < viejo for m in ms) else "ok", detalle="sin confirmar")

def _carros(con, est, donde):
    sql = f"""SELECT c.*, v.codigo via, e.codigo est FROM carro c JOIN via v ON v.id=c.via_id JOIN estacion e ON e.id=v.estacion_id
              WHERE c.en_linea=1 AND {donde}"""
    args = []
    if est:
        sql += " AND v.estacion_id=?"; args.append(est)
    return filas(con, sql + " ORDER BY e.codigo, v.codigo, c.posicion", *args)

def p_inspeccion(con, est, u):
    cs = _carros(con, est, "c.inspeccion_pendiente=1")
    return _panel(len(cs), ["Equipo", "Estación", "Vía", "Tipo", "Estado"],
                  [[f"{c['inicial']} {c['numero']}", c["est"], c["via"], c["tipo_aar"] or c["tipo"], "Mal orden" if c["mal_orden"] else "En patio"]
                   for c in cs], nivel="aviso" if cs else "ok", detalle="carros")

def p_pesaje(con, est, u):
    cs = _carros(con, est, "c.cargado=1 AND NOT EXISTS (SELECT 1 FROM pesaje p WHERE p.carro_id=c.id AND p.creado_en >= COALESCE(c.llegada,''))")
    return _panel(len(cs), ["Equipo", "Estación", "Vía", "Tipo", "Llegó"],
                  [[f"{c['inicial']} {c['numero']}", c["est"], c["via"], c["tipo_aar"] or c["tipo"], _local(c["llegada"])] for c in cs],
                  detalle="carros cargados", nota="Lista de apoyo, no una orden de pesaje.")

def p_intercambios(con, est, u):
    propio = parametro(con, "ferrocarril_scac")
    ts = [t for t in _trenes(con, est, "t.estado IN ('anticipado','en_formación')", orden="t.ferrocarril, t.id")
          if t["ferrocarril"] and t["ferrocarril"] != propio]
    grupos = {}
    for t in ts:
        g = grupos.setdefault(t["ferrocarril"], {"recibir": 0, "entregar": 0, "carros": 0})
        g["recibir" if t["estado"] == "anticipado" else "entregar"] += 1
        g["carros"] += t["n"]
    return _panel(len(ts), ["Ferrocarril", "Por recibir", "Por entregar", "Carros"],
                  [[k, v["recibir"], v["entregar"], v["carros"]] for k, v in sorted(grupos.items())], detalle="trenes")

def p_alertas(con, est, u):
    al = alertas(con, u)
    return _panel(len(al), ["Nivel", "Alerta"], [["ALTA" if a["nivel"] == "alta" else "Media", a["texto"]] for a in al],
                  nivel="alerta" if any(a["nivel"] == "alta" for a in al) else "aviso" if al else "ok", detalle="activas",
                  nota="Para toda la red: no se filtran por terminal.")

def p_edi(con, est, u):
    desde = _utc(hours=24)
    dia = {r["estado"]: r["n"] for r in con.execute("SELECT estado, COUNT(*) n FROM mensaje_edi WHERE fecha >= ? GROUP BY estado", (desde,))}
    pend = {k: con.execute(f"SELECT COUNT(*) FROM mensaje_edi WHERE {w}").fetchone()[0] for k, w in edi.PENDIENTES.items()}
    fs = [["Por autorizar", pend["autorizar"]], ["Autorizados por enviar", pend["enviar"]], ["Por conciliar", pend["conciliar"]],
          ["Con errores", pend["errores"]]]
    fs += [[f"Hoy · {edi.ESTADOS.get(k, 'Con errores' if k == 'con_errores' else k)}", v] for k, v in sorted(dia.items())]
    return _panel(pend["errores"] + pend["autorizar"], ["Estado", "Mensajes"], fs,
                  nivel="alerta" if pend["errores"] else "aviso" if pend["autorizar"] or pend["conciliar"] else "ok",
                  detalle="con errores o por autorizar", nota="Para toda la red. Los mensajes no se transmiten desde este prototipo.")

def _pct(a, b):
    return f"{round(100 * a / b)} %" if b else "sin datos"

def indicadores_cumplimiento(con, est=None):
    """Cada indicador con su definición, fórmula, fuente y periodo (sección 20 del prompt)."""
    d24 = _utc(hours=24)
    via_est, a = ("AND v.estacion_id=?", [est]) if est else ("", [])
    mov = con.execute(f"""SELECT SUM(m.estado='confirmado') c, COUNT(*) n FROM movimiento m JOIN via v ON v.id=COALESCE(m.destino_id, m.origen_id)
                          WHERE m.estado IN ('confirmado','programado') AND m.creado_en >= ? {via_est}""", (d24, *a)).fetchone()
    pes = con.execute(f"SELECT SUM(p.valido) b, COUNT(*) n FROM pesaje p LEFT JOIN via v ON v.id=p.via_id WHERE p.creado_en >= ? {via_est}",
                      (d24, *a)).fetchone()
    ins = con.execute(f"""SELECT SUM(i.resultado='aprobado') b, COUNT(*) n FROM inspeccion i LEFT JOIN via v ON v.id=i.via_id
                          WHERE i.creada_en >= ? {via_est}""", (d24, *a)).fetchone()
    e = con.execute("SELECT SUM(estado<>'con_errores') b, COUNT(*) n FROM mensaje_edi WHERE direccion='entrante' AND fecha >= ?", (d24,)).fetchone()
    tiempo = [0, 0]
    for t in _trenes(con, est, "t.estado='recibido' AND t.recibido_en >= ? AND t.eta IS NOT NULL", (_utc(days=7),)):
        try:
            eta = datetime.fromisoformat(t["eta"].replace(" ", "T")).astimezone(timezone.utc)
            llego = datetime.fromisoformat(t["recibido_en"])
        except (TypeError, ValueError):
            continue
        tiempo[1] += 1
        tiempo[0] += llego <= eta + timedelta(minutes=30)
    return [
        ("Movimientos confirmados", _pct(mov["c"] or 0, mov["n"]), "Movimientos programados en 24 h que ya se confirmaron.",
         "confirmados ÷ (confirmados + programados) creados en 24 h", "movimiento", "24 horas"),
        ("Pesajes válidos para cobro", _pct(pes["b"] or 0, pes["n"]), "Pesajes hechos con báscula calibrada.",
         "pesajes válidos ÷ pesajes", "pesaje", "24 horas"),
        ("Inspecciones aprobadas", _pct(ins["b"] or 0, ins["n"]), "Inspecciones con resultado «aprobado».",
         "aprobadas ÷ inspecciones", "inspeccion", "24 horas"),
        ("EDI entrantes sin errores", _pct(e["b"] or 0, e["n"]), "Mensajes EDI recibidos que pasaron la validación (red completa).",
         "entrantes sin errores ÷ entrantes", "mensaje_edi", "24 horas"),
        ("Trenes recibidos a tiempo", _pct(*tiempo), "Trenes recibidos a más tardar 30 minutos después de su ETA.",
         "recibidos ≤ ETA + 30 min ÷ recibidos con ETA", "tren", "7 días"),
    ]

def p_cumplimiento(con, est, u):
    ind = indicadores_cumplimiento(con, est)
    return _panel(None, ["Indicador", "Valor", "Fórmula", "Periodo"], [[n, v, f, p] for n, v, _d, f, _s, p in ind],
                  nota="«sin datos»: no hubo registros en el periodo.")

FUNCIONES = {k: globals()["p_" + k] for k in PANELES}

def leer(con, pizarra, usuario):
    """Datos para el monitor: la configuración y cada panel."""
    est = pizarra["estacion_id"]
    e = _est(con, est)
    paneles = []
    for pid in [p for p in json.loads(pizarra["paneles"] or "[]") if p in PANELES]:
        titulo, explica = PANELES[pid]
        paneles.append({"id": pid, "titulo": titulo, "explica": explica, **FUNCIONES[pid](con, est, usuario)})
    from .simulacion import es_practica
    return {"id": pizarra["id"], "nombre": pizarra["nombre"], "area": f"{e['codigo']} · {e['nombre']}" if e else "Toda la red",
            "ajustes": {k: pizarra[k] for k in ("rotacion_seg", "por_pantalla", "texto", "resolucion", "actualizar_seg", "tema")},
            "paneles": paneles, "generado": datetime.now().strftime("%H:%M:%S"), "practica": es_practica(con),
            "ferrocarril": parametro(con, "ferrocarril_nombre")}

def una_pizarra(con, ident):
    return una(con, "SELECT * FROM pizarra WHERE id=? AND activa=1", ident, error="Esa pizarra no existe.")

# ---------------------------------------------------------------- configuración
CAMPOS = [C("nombre", "Nombre de la pizarra", req=True), C("estacion_id", "Área (terminal); vacío = toda la red", "entero", opciones="estaciones"),
          *[C("p_" + k, t, "casilla", valor=1) for k, (t, _x) in PANELES.items()],
          C("por_pantalla", "Paneles a la vez", req=True, opciones=POR_PANTALLA, valor="4"),
          C("rotacion_seg", "Segundos por pantalla (rotación)", "entero", True, valor=20),
          C("texto", "Tamaño de texto", req=True, opciones=list(TEXTO.items()), valor="grande"),
          C("resolucion", "Resolución del monitor", req=True, opciones=list(RESOLUCION.items()), valor="auto"),
          C("actualizar_seg", "Actualizar datos cada (segundos)", "entero", True, valor=60),
          C("tema", "Colores", req=True, opciones=list(TEMA.items()), valor="institucional")]

def _datos(d):
    paneles = [k for k in PANELES if d.get("p_" + k)]
    if not paneles:
        raise ReglaError("Elige al menos un panel.", 400)
    if not 5 <= d["rotacion_seg"] <= 600:
        raise ReglaError("La rotación debe ser de 5 a 600 segundos.", 400)
    if not 15 <= d["actualizar_seg"] <= 3600:
        raise ReglaError("La actualización debe ser de 15 a 3600 segundos (más seguido cargaría la base sin necesidad).", 400)
    return {"nombre": d["nombre"][:80], "estacion_id": d["estacion_id"], "paneles": json.dumps(paneles), "por_pantalla": int(d["por_pantalla"]),
            "rotacion_seg": d["rotacion_seg"], "texto": d["texto"], "resolucion": d["resolucion"], "actualizar_seg": d["actualizar_seg"],
            "tema": d["tema"]}

@vista("pizarra", "pizarras", "Pizarras",
       fila=[("ver_pizarra", "Abrir en pantalla"), ("pizarra.editar", "Configurar"), ("pizarra.quitar", "Quitar")],
       nota="Abre una pizarra en el monitor y pulsa F11 o «Pantalla completa». Se actualiza sola; no hace falta tocarla.")
def lista(con, f):
    out = []
    for p in filas(con, "SELECT p.*, e.codigo est FROM pizarra p LEFT JOIN estacion e ON e.id=p.estacion_id WHERE p.activa=1 ORDER BY p.id"):
        paneles = [PANELES[x][0] for x in json.loads(p["paneles"]) if x in PANELES]
        valores = {"nombre": p["nombre"], "estacion_id": p["estacion_id"] or "", "por_pantalla": str(p["por_pantalla"]),
                   "rotacion_seg": p["rotacion_seg"], "texto": p["texto"], "resolucion": p["resolucion"],
                   "actualizar_seg": p["actualizar_seg"], "tema": p["tema"],
                   **{"p_" + k: 1 if k in json.loads(p["paneles"]) else 0 for k in PANELES}}
        out.append({"_id": p["id"], "_valores": valores, "#": p["id"], "Pizarra": p["nombre"], "Área": p["est"] or "Toda la red",
                    "Paneles": f"{len(paneles)}: " + ", ".join(paneles), "A la vez": p["por_pantalla"],
                    "Rotación": f"{p['rotacion_seg']} s", "Texto": TEXTO.get(p["texto"], p["texto"]),
                    "Resolución": RESOLUCION.get(p["resolucion"], p["resolucion"]), "Actualiza": f"{p['actualizar_seg']} s",
                    "Colores": TEMA.get(p["tema"], p["tema"])})
    return out

@vista("pizarra", "indicadores", "Indicadores de cumplimiento", filtros=[C("estacion", "Terminal", "entero", opciones="estaciones")],
       nota="Definición, fórmula, fuente y periodo de cada indicador de las pizarras.")
def ver_indicadores(con, f):
    return [{"Indicador": n, "Valor": v, "Definición": d, "Fórmula": fo, "Fuente (tabla)": s, "Periodo": p}
            for n, v, d, fo, s, p in indicadores_cumplimiento(con, f.get("estacion") or None)]

@accion("pizarra", "nueva", "Nueva pizarra", "maestros", CAMPOS,
        "Elige qué paneles muestra y cómo. Con más paneles a la vez, el texto se ve más pequeño.")
def nueva(con, u, d):
    pid = insertar(con, "pizarra", {**_datos(d), "activa": 1, "creada_por": u["nombre"]})
    return {"mensaje": f"Pizarra «{d['nombre']}» creada (#{pid}). Ábrela con «Abrir en pantalla»."}

@accion("pizarra", "editar", "Configurar pizarra", "maestros", [C("id", "Pizarra", "entero", True, valor="oculto"), *CAMPOS], oculta=True)
def editar(con, u, d):
    p = una_pizarra(con, d["id"])
    actualizar(con, "pizarra", p["id"], _datos(d))
    return {"mensaje": f"Pizarra «{d['nombre']}» guardada. Los monitores que la tengan abierta toman el cambio en su próxima actualización."}

@accion("pizarra", "quitar", "Quitar pizarra", "maestros", [C("id", "Pizarra", "entero", True, valor="oculto")],
        "La pizarra deja de aparecer; los monitores que la tengan abierta mostrarán un aviso.", oculta=True)
def quitar(con, u, d):
    p = una_pizarra(con, d["id"])
    actualizar(con, "pizarra", p["id"], {"activa": 0})
    return {"mensaje": f"Pizarra «{p['nombre']}» quitada."}

@fuente("pizarras")
def _opciones(con):
    return [(p["id"], p["nombre"]) for p in filas(con, "SELECT id, nombre FROM pizarra WHERE activa=1 ORDER BY id")]
