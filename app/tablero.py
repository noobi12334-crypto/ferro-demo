"""Tablero de Inicio (centro de control): 23 indicadores con filtros, origen y hora de cada dato.

Solo lee. Cada indicador dice de qué tabla sale, la hora del último registro de esa tabla y qué filtros usa. Si un
filtro activo no aplica a un indicador (por ejemplo, la fecha a un conteo de lo que hay HOY en el patio, del que no se
guarda historia), el indicador lo dice en vez de ignorarlo en silencio.
"""
import sqlite3
from datetime import date, datetime, timedelta, timezone

from . import db, edi, red, simulacion
from .alertas import alertas
from .nucleo import ROLES, ReglaError, filas, parametro, puede
from .pizarras import horas_turno

FILTROS = {"fecha": "Fecha", "turno": "Turno", "patio": "Patio (tipo de vía)", "estacion": "Estación", "usuario": "Usuario",
           "tipo": "Tipo de unidad", "cliente": "Cliente", "tren": "Tren", "estado": "Estado operativo"}
ESTADOS = {"cargado": "Cargados", "vacio": "Vacíos", "disponible": "Disponibles", "restringido": "Restringidos (retención o restricción)",
           "mal_orden": "En mantenimiento (mal orden)", "inspeccion": "Con inspección pendiente", "en_tren": "En un tren activo"}
PATIOS = {"recepcion": "Recepción", "clasificacion": "Clasificación", "cliente": "Vía de cliente", "taller": "Taller",
          "rampa": "Rampa", "intercambio": "Intercambio", "combustible": "Combustible"}
ACTIVOS = ("en_formación", "anticipado")

# expresiones SQL reutilizables sobre el carro «c»
RETENIDO = "EXISTS (SELECT 1 FROM retencion r WHERE r.carro_id=c.id AND r.liberada_en IS NULL)"
EN_TREN = """EXISTS (SELECT 1 FROM tren_carro x JOIN tren t ON t.id=x.tren_id WHERE x.inicial=c.inicial AND x.numero=c.numero
             AND t.estado IN ('en_formación','anticipado'))"""
RESTRINGIDO = f"(COALESCE(c.restriccion,'')<>'' OR {RETENIDO})"
DISPONIBLE = f"(c.cargado=0 AND c.mal_orden=0 AND c.inspeccion_pendiente=0 AND c.almacenado=0 AND NOT {RESTRINGIDO} AND NOT {EN_TREN})"
CONDICION = {"cargado": "c.cargado=1", "vacio": "c.cargado=0", "disponible": DISPONIBLE, "restringido": RESTRINGIDO,
             "mal_orden": "c.mal_orden=1", "inspeccion": "c.inspeccion_pendiente=1", "en_tren": EN_TREN}

def periodo(con, f):
    """(desde, hasta, texto) en UTC ISO, según fecha (por defecto hoy) y turno (vacío = todo el día)."""
    try:
        dia = date.fromisoformat(f.get("fecha") or date.today().isoformat())
    except ValueError:
        raise ReglaError("Fecha no válida.", 400)
    inicio = datetime.combine(dia, datetime.min.time())
    desde, hasta, texto = inicio, inicio + timedelta(days=1), f"{dia:%d/%m/%Y}, todo el día"
    if f.get("turno"):
        horas = horas_turno(con)
        try:
            i = int(f["turno"]) - 1
            h, m = horas[i]
        except (ValueError, IndexError):
            raise ReglaError("Turno no válido.", 400)
        desde = inicio.replace(hour=h, minute=m)
        sh, sm = horas[(i + 1) % len(horas)]
        hasta = inicio.replace(hour=sh, minute=sm) + (timedelta(days=1) if (sh, sm) <= (h, m) else timedelta())
        texto = f"{dia:%d/%m/%Y}, turno {i + 1} ({desde:%H:%M} a {hasta:%H:%M})"
    utc = lambda d: d.astimezone(timezone.utc).isoformat(timespec="seconds")
    return utc(desde), utc(hasta), texto

def _local(iso):
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(str(iso).replace(" ", "T"))
    except ValueError:
        return str(iso)[:16]
    return (d.astimezone() if d.tzinfo else d).strftime("%d/%m %H:%M")

def _ultimo(con, sql):
    try:
        return _local(con.execute(sql).fetchone()[0])
    except sqlite3.Error:
        return None

class Consulta:
    """Arma las condiciones de cada familia de datos según los filtros."""
    def __init__(self, con, f, u):
        self.con, self.f, self.u = con, f, u
        self.desde, self.hasta, self.texto_periodo = periodo(con, f)
        self.tren = None
        if f.get("tren"):
            self.tren = con.execute("SELECT * FROM tren WHERE id=?", (f["tren"],)).fetchone()
            if not self.tren:
                raise ReglaError("Ese tren no existe.", 404)

    def carros(self, extra=None, sin_estado=False):
        """Condición y argumentos sobre carro c / via v para carros en línea."""
        w, a = ["c.en_linea=1"], []
        f = self.f
        if f.get("estacion"):
            w.append("v.estacion_id=?"); a.append(f["estacion"])
        if f.get("patio"):
            w.append("v.tipo=?"); a.append(f["patio"])
        if f.get("tipo"):
            w.append("(c.tipo=? OR c.tipo_aar=?)"); a += [f["tipo"], f["tipo"]]
        if f.get("cliente"):
            w.append("""(v.cliente_id=? OR EXISTS (SELECT 1 FROM guia g WHERE g.inicial=c.inicial AND g.numero_carro=c.numero
                        AND g.estado IN ('activa','emitida') AND ? IN (g.consignatario_id, g.remitente_id, g.pagador_id)))""")
            a += [f["cliente"], f["cliente"]]
        if self.tren:
            w.append("EXISTS (SELECT 1 FROM tren_carro x WHERE x.tren_id=? AND x.inicial=c.inicial AND x.numero=c.numero)")
            a.append(self.tren["id"])
        if f.get("estado") and not sin_estado:
            w.append(CONDICION[f["estado"]])
        if extra:
            w.append(extra)
        return " AND ".join(w), a

    def contar_carros(self, extra=None, sin_estado=False):
        w, a = self.carros(extra, sin_estado)
        return self.con.execute(f"SELECT COUNT(*) FROM carro c JOIN via v ON v.id=c.via_id WHERE {w}", a).fetchone()[0]

    def trenes(self, donde, args=()):
        w, a = [donde], list(args)
        if self.f.get("estacion"):
            w.append("t.estacion_id=?"); a.append(self.f["estacion"])
        if self.tren:
            w.append("t.id=?"); a.append(self.tren["id"])
        return " AND ".join(w), a

    def contar_trenes(self, donde, args=()):
        w, a = self.trenes(donde, args)
        return self.con.execute(f"SELECT COUNT(*) FROM tren t WHERE {w}", a).fetchone()[0]

def _ind(id_, titulo, valor, detalle, ir, origen, actualizado, usa, nivel="ok", definicion=""):
    return {"id": id_, "titulo": titulo, "valor": valor, "detalle": detalle, "ir": ir, "origen": origen,
            "actualizado": actualizado, "usa": sorted(usa), "nivel": nivel, "definicion": definicion}

CARRO = {"estacion", "patio", "tipo", "cliente", "tren", "estado"}

def _capacitacion(ruta_db, f):
    """Avance de los ejercicios del simulador, leyendo cada base de práctica sin modificarla."""
    from .simulacion import EJERCICIOS
    real = db.conectar(ruta_db)
    try:
        nombres = [r[0] for r in real.execute("SELECT nombre FROM usuario WHERE activo=1")]
    finally:
        real.close()
    if f.get("usuario"):
        nombres = [n for n in nombres if n == f["usuario"]]
    hechos, personas, ultimo = 0, 0, None
    for n in nombres:
        ruta = simulacion.ruta_practica(ruta_db, n)
        if not ruta.is_file():
            continue
        try:
            c = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
            try:
                if c.execute("SELECT valor FROM parametro WHERE clave=?", (simulacion.MARCA,)).fetchone()[0] != "1":
                    continue
                r = c.execute("SELECT COUNT(completado_en), MAX(COALESCE(completado_en, iniciado_en)) FROM sim_ejercicio").fetchone()
            finally:
                c.close()
        except (sqlite3.Error, TypeError):
            continue
        personas += 1
        hechos += r[0]
        ultimo = max(filter(None, [ultimo, r[1]]), default=None)
    total = personas * len(EJERCICIOS)
    return hechos, total, personas, _local(ultimo)

def calcular(con, u, f, ruta_db=None):
    f = {k: v for k, v in f.items() if k in FILTROS and v not in (None, "")}
    if f.get("estado") and f["estado"] not in ESTADOS:
        raise ReglaError("Estado operativo no válido.", 400)
    if f.get("usuario") and not puede(u, "personal"):
        raise ReglaError("El filtro por usuario es solo para supervisión.", 403)
    q = Consulta(con, f, u)
    d, h = q.desde, q.hasta
    usr = f.get("usuario")
    ult_carro = _ultimo(con, "SELECT MAX(COALESCE(confirmado_en, creado_en)) FROM movimiento")
    ult_tren = _ultimo(con, "SELECT MAX(MAX(creado_en), COALESCE(MAX(recibido_en),''), COALESCE(MAX(despachado_en),'')) FROM tren")
    ult_edi = _ultimo(con, "SELECT MAX(fecha) FROM mensaje_edi")
    est_f = {"estacion": f["estacion"]} if f.get("estacion") else {}
    out = []

    # ---- carros (estado actual: no hay historia por fecha)
    inv = {"modulo": "patio", "vista": "patio.inventario", "filtros": est_f}
    total = q.contar_carros()
    out.append(("Carros", [
        _ind("total", "Unidades de arrastre", total, "en línea", inv, "carro", ult_carro, CARRO, definicion="Carros en línea en las vías."),
        _ind("cargados", "Carros cargados", q.contar_carros("c.cargado=1"), "", {**inv, "filtros": {**est_f, "estado": "1"}}, "carro", ult_carro, CARRO),
        _ind("vacios", "Carros vacíos", q.contar_carros("c.cargado=0"), "", {**inv, "filtros": {**est_f, "estado": "0"}}, "carro", ult_carro, CARRO),
        _ind("disponibles", "Carros disponibles", q.contar_carros(DISPONIBLE), "vacíos y libres", inv, "carro, retencion, tren", ult_carro, CARRO,
             definicion="Vacíos, sin mal orden, retención, restricción ni inspección pendiente, y fuera de un tren activo."),
        _ind("restringidos", "Carros restringidos", n := q.contar_carros(RESTRINGIDO), "retención o restricción",
             {"modulo": "retenciones", "vista": "retenciones.activas"}, "carro, retencion", ult_carro, CARRO, "aviso" if n else "ok"),
        _ind("mantenimiento", "Carros en mantenimiento", n := q.contar_carros("c.mal_orden=1"), "mal orden",
             {"modulo": "reportes", "vista": "reportes.mal_orden"}, "carro", ult_carro, CARRO, "aviso" if n else "ok"),
    ]))

    # ---- trenes y locomotoras
    lw, la = ["l.estado='servicio'", """NOT EXISTS (SELECT 1 FROM tren_locomotora tl JOIN tren t ON t.id=tl.tren_id
                                         WHERE tl.locomotora_id=l.id AND t.estado IN ('en_formación','anticipado'))"""], []
    if f.get("estacion"):
        lw.append("l.estacion_id=?"); la.append(f["estacion"])
    locos = con.execute(f"SELECT COUNT(*) FROM locomotora l WHERE {' AND '.join(lw)}", la).fetchone()[0]
    if q.tren:
        locos = con.execute("SELECT COUNT(*) FROM tren_locomotora WHERE tren_id=?", (q.tren["id"],)).fetchone()[0]
    propio = parametro(con, "ferrocarril_scac")
    trenes_ir = {"modulo": "trenes", "vista": "trenes.trenes"}
    out.append(("Trenes y locomotoras", [
        _ind("locomotoras", "Locomotoras disponibles" if not q.tren else "Locomotoras del tren", locos,
             "en servicio y libres" if not q.tren else "asignadas", {"modulo": "trenes", "vista": "trenes.locomotoras"}, "locomotora",
             _ultimo(con, "SELECT MAX(COALESCE((SELECT MAX(creada_en) FROM locomotora),''), COALESCE((SELECT MAX(asignada_en) FROM tren_locomotora),''))")
             or None, {"estacion", "tren"}),
        _ind("activos", "Trenes activos", q.contar_trenes("t.estado IN ('en_formación','anticipado')"), "en formación o por llegar",
             trenes_ir, "tren", ult_tren, {"estacion", "tren"}),
        _ind("programados", "Trenes programados", q.contar_trenes("t.estado='anticipado'"), "anunciados por llegar", trenes_ir, "tren",
             ult_tren, {"estacion", "tren"}),
        _ind("recibidos", "Trenes recibidos", q.contar_trenes("t.estado='recibido' AND t.recibido_en >= ? AND t.recibido_en < ?", (d, h)),
             "en el periodo", trenes_ir, "tren", ult_tren, {"estacion", "tren", "fecha", "turno"},
             definicion="Por la hora real de recibo (se guarda desde la versión de las pizarras)."),
        _ind("entregados", "Trenes entregados", q.contar_trenes("t.estado='despachado' AND t.despachado_en >= ? AND t.despachado_en < ?", (d, h)),
             "despachados en el periodo", trenes_ir, "tren", ult_tren, {"estacion", "tren", "fecha", "turno"}),
        _ind("intercambios", "Intercambios ferroviarios",
             q.contar_trenes("t.estado IN ('en_formación','anticipado') AND COALESCE(t.ferrocarril,'')<>'' AND t.ferrocarril<>?", (propio,)),
             "trenes de otro ferrocarril por recibir o entregar", {"modulo": "reportes", "vista": "reportes.intercambios"}, "tren", ult_tren,
             {"estacion", "tren"}),
    ]))

    # ---- patios
    vw, va = ["1=1"], []
    if f.get("estacion"):
        vw.append("v.estacion_id=?"); va.append(f["estacion"])
    if f.get("patio"):
        vw.append("v.tipo=?"); va.append(f["patio"])
    vias = filas(con, f"""SELECT v.longitud_m, (SELECT COALESCE(SUM(c.longitud_m),0) FROM carro c WHERE c.via_id=v.id AND c.en_linea=1) ocupado
                          FROM via v WHERE {' AND '.join(vw)}""", *va)
    metros = sum(v["longitud_m"] for v in vias)
    ocupados = sum(min(v["ocupado"], v["longitud_m"]) for v in vias)
    libres = sum(1 for v in vias if v["longitud_m"] - v["ocupado"] >= 20)
    ocup = round(100 * ocupados / metros) if metros else None
    mw, ma = ["m.estado='programado'"], []
    if f.get("estacion"):
        mw.append("COALESCE(vd.estacion_id, vo.estacion_id)=?"); ma.append(f["estacion"])
    if f.get("patio"):
        mw.append("COALESCE(vd.tipo, vo.tipo)=?"); ma.append(f["patio"])
    if f.get("tipo"):
        mw.append("(c.tipo=? OR c.tipo_aar=?)"); ma += [f["tipo"], f["tipo"]]
    if f.get("cliente"):
        mw.append("m.cliente_id=?"); ma.append(f["cliente"])
    if usr:
        mw.append("m.creado_por=?"); ma.append(usr)
    movs = con.execute(f"""SELECT COUNT(*) FROM movimiento m JOIN carro c ON c.id=m.carro_id LEFT JOIN via vo ON vo.id=m.origen_id
                           LEFT JOIN via vd ON vd.id=m.destino_id WHERE {' AND '.join(mw)}""", ma).fetchone()[0]
    pw, pa = ["p.estado='abierto'"], []
    if f.get("cliente"):
        pw.append("p.cliente_id=?"); pa.append(f["cliente"])
    if f.get("tipo"):
        pw.append("p.tipo=?"); pa.append(f["tipo"])
    pedidos = con.execute(f"SELECT COUNT(*), COALESCE(SUM(p.fecha_requerida < ?), 0) FROM pedido p WHERE {' AND '.join(pw)}",
                          [date.today().isoformat(), *pa]).fetchone()
    out.append(("Patios y servicio", [
        _ind("ocupacion", "Ocupación de patios", f"{ocup} %" if ocup is not None else "sin vías", f"{ocupados:,.0f} de {metros:,.0f} m",
             {"modulo": "red", "vista": "red.mapa"}, "via, carro", ult_carro, {"estacion", "patio"},
             "alerta" if (ocup or 0) >= 90 else "aviso" if (ocup or 0) >= 75 else "ok",
             definicion="Metros ocupados por carros sobre metros de vía."),
        _ind("vias", "Disponibilidad de vías", libres, f"de {len(vias)} vías con 20 m libres o más",
             {"modulo": "reportes", "vista": "reportes.vias", "filtros": est_f}, "via, carro", ult_carro, {"estacion", "patio"},
             definicion="Vías con al menos 20 m libres (largo de un carro, aprox.)."),
        _ind("movimientos", "Movimientos pendientes", movs, "programados sin confirmar", {"modulo": "patio", "vista": "patio.movimientos"},
             "movimiento", ult_carro, {"estacion", "patio", "tipo", "cliente", "usuario"}, "aviso" if movs else "ok"),
        _ind("solicitudes", "Solicitudes de servicio", pedidos[0], f"pedidos de carros abiertos · {pedidos[1]} con fecha vencida",
             {"modulo": "pedidos", "vista": "pedidos.pedidos"}, "pedido", _ultimo(con, "SELECT MAX(creado_en) FROM pedido"),
             {"cliente", "tipo"}, "aviso" if pedidos[1] else "ok"),
    ]))

    # ---- seguridad
    iw, ia_ = ["i.creada_en >= ? AND i.creada_en < ?", "i.resultado='falla'"], [d, h]
    sw, sa = ["p.creado_en >= ? AND p.creado_en < ?", "p.sobrepeso_kg > 0"], [d, h]
    for w_, a_, alias, quien in ((iw, ia_, "i", "creada_por"), (sw, sa, "p", "creado_por")):
        if f.get("estacion"):
            w_.append("v.estacion_id=?"); a_.append(f["estacion"])
        if f.get("patio"):
            w_.append("v.tipo=?"); a_.append(f["patio"])
        if f.get("tipo"):
            w_.append("(c.tipo=? OR c.tipo_aar=?)"); a_ += [f["tipo"], f["tipo"]]
        if usr:
            w_.append(f"{alias}.{quien}=?"); a_.append(usr)
    fallas = con.execute(f"""SELECT COUNT(*) FROM inspeccion i JOIN carro c ON c.id=i.carro_id LEFT JOIN via v ON v.id=i.via_id
                             WHERE {' AND '.join(iw)}""", ia_).fetchone()[0]
    sobre = con.execute(f"""SELECT COUNT(*) FROM pesaje p JOIN carro c ON c.id=p.carro_id LEFT JOIN via v ON v.id=p.via_id
                            WHERE {' AND '.join(sw)}""", sa).fetchone()[0]
    al = [a for a in alertas(con, u) if a["nivel"] == "alta"]
    peligrosos = sum(x["peligrosos"] for x in red.indicadores(con)
                     if not f.get("estacion") or x["id"] == f["estacion"])
    out.append(("Seguridad", [
        _ind("incidencias", "Incidencias operativas", fallas + sobre, f"{fallas} inspecciones con falla · {sobre} pesajes con sobrepeso",
             {"modulo": "patio", "vista": "patio.inspecciones"}, "inspeccion, pesaje",
             _ultimo(con, "SELECT MAX(COALESCE((SELECT MAX(creada_en) FROM inspeccion),''), COALESCE((SELECT MAX(creado_en) FROM pesaje),''))"),
             {"fecha", "turno", "estacion", "patio", "tipo", "usuario"}, "aviso" if fallas + sobre else "ok",
             definicion="Inspecciones con falla y pesajes con sobrepeso en el periodo (el programa no tiene otro registro de incidencias)."),
        _ind("alertas", "Alertas de seguridad", len(al), f"urgentes · {peligrosos} carros con materiales peligrosos en línea",
             {"modulo": "reportes", "vista": "reportes.peligrosos"}, "alertas, guia, mercancia", "calculado " + datetime.now().strftime("%d/%m %H:%M"), {"estacion"} if f.get("estacion") else set(),
             "alerta" if al else "ok", definicion="Alertas urgentes de Inicio (de toda la red) y carros con materiales peligrosos."),
    ]))

    # ---- EDI
    ew, ea = [], []
    if usr:
        ew.append("usuario=?"); ea.append(usr)
    if q.tren:
        ew.append("id=?"); ea.append(q.tren["mensaje_id"] or -1)
    extra = (" AND " + " AND ".join(ew)) if ew else ""
    pend = con.execute(f"SELECT COUNT(*) FROM mensaje_edi WHERE ({edi.PENDIENTES['autorizar']} OR {edi.PENDIENTES['enviar']} OR {edi.PENDIENTES['conciliar']}){extra}",
                       ea).fetchone()[0]
    proc = con.execute(f"SELECT COUNT(*) FROM mensaje_edi WHERE fecha >= ? AND fecha < ? AND estado NOT IN ('con_errores','rechazado','duplicado'){extra}",
                       (d, h, *ea)).fetchone()[0]
    rech = con.execute(f"SELECT COUNT(*) FROM mensaje_edi WHERE fecha >= ? AND fecha < ? AND estado IN ('con_errores','rechazado'){extra}",
                       (d, h, *ea)).fetchone()[0]
    edi_ir = {"modulo": "edi", "vista": "edi.mensajes"}
    usa_edi = {"usuario", "tren"}
    out.append(("Mensajes EDI", [
        _ind("edi_pendientes", "EDI pendientes", pend, "por autorizar, enviar o conciliar", {**edi_ir, "filtros": {"pendiente": "autorizar"}},
             "mensaje_edi", ult_edi, usa_edi, "aviso" if pend else "ok"),
        _ind("edi_procesados", "EDI procesados", proc, "en el periodo", edi_ir, "mensaje_edi", ult_edi, usa_edi | {"fecha", "turno"}),
        _ind("edi_rechazados", "EDI rechazados", rech, "con errores o rechazados en el periodo", {**edi_ir, "filtros": {"pendiente": "errores"}},
             "mensaje_edi", ult_edi, usa_edi | {"fecha", "turno"}, "alerta" if rech else "ok"),
    ]))

    # ---- documentación y capacitación
    dw, da = ["creado_en >= ? AND creado_en < ?"], [d, h]
    if usr:
        dw.append("(creado_por=? OR emitido_por=?)"); da += [usr, usr]
    if q.tren:
        dw.append("referencia=?"); da.append(str(q.tren["id"]))
    docs = {r["estado"]: r["n"] for r in con.execute(f"SELECT estado, COUNT(*) n FROM documento WHERE {' AND '.join(dw)} GROUP BY estado", da)}
    hechos, total_ej, personas, ult_ej = _capacitacion(ruta_db, f)
    out.append(("Documentación y capacitación", [
        _ind("documentos", "Estado de la documentación", docs.get("borrador", 0), " · ".join(
            f"{n} {e}" for e, n in sorted(docs.items())) or "sin documentos en el periodo", {"modulo": "documentos", "vista": "documentos.documentos"},
             "documento", _ultimo(con, "SELECT MAX(actualizado_en) FROM documento"), {"fecha", "turno", "usuario", "tren"},
             "aviso" if docs.get("borrador") else "ok", definicion="Documentos en borrador (sin emitir) creados en el periodo."),
        _ind("capacitacion", "Avance de la autocapacitación", f"{round(100 * hechos / total_ej)} %" if total_ej else "sin datos",
             f"{hechos} de {total_ej} ejercicios · {personas} persona(s)" if total_ej else "nadie ha usado el simulador",
             {"modulo": "simulacion", "vista": "simulacion.ejercicios"}, "simulador (bases de práctica)", ult_ej, {"usuario"},
             definicion="Ejercicios del simulador completados. El módulo de cursos y exámenes aún no existe."),
    ]))

    activos = set(f)
    for _, inds in out:
        for i in inds:
            i["no_usa"] = [FILTROS[k] for k in FILTROS if k in activos and k not in i["usa"]]
    return {"grupos": [{"titulo": t, "indicadores": inds} for t, inds in out], "periodo": q.texto_periodo,
            "generado": datetime.now().strftime("%d/%m/%Y %H:%M:%S"), "practica": simulacion.es_practica(con),
            "origen": "Base local de FerroGestión (SQLite) en este equipo",
            "sincronizacion": "En vivo con esta base. No hay conexión con sistemas externos (RC2, Railinc, UMLER): no están configurados.",
            "ultimo_edi": _ultimo(con, "SELECT MAX(fecha) FROM mensaje_edi WHERE direccion='entrante'"),
            "filtros": f, "opciones": opciones(con, u)}

def opciones(con, u):
    est = [(r["id"], f"{r['codigo']} · {r['nombre']}") for r in con.execute(
        "SELECT id, codigo, nombre FROM estacion WHERE id IN (SELECT estacion_id FROM via) ORDER BY codigo")]
    tipos = sorted({r[0] for r in con.execute("SELECT tipo FROM carro UNION SELECT tipo_aar FROM carro WHERE tipo_aar IS NOT NULL") if r[0]})
    patios = [(t, PATIOS.get(t, t)) for (t,) in con.execute("SELECT DISTINCT tipo FROM via ORDER BY tipo")]
    trenes = [(r["id"], f"#{r['id']} {r['identificacion']} ({r['estado'].replace('_', ' ')})") for r in con.execute(
        "SELECT id, identificacion, estado FROM tren WHERE estado<>'anulado' ORDER BY (estado IN ('en_formación','anticipado')) DESC, id DESC LIMIT 60")]
    clientes = [(r["id"], r["nombre"]) for r in con.execute("SELECT id, nombre FROM cliente ORDER BY nombre LIMIT 300")]
    turnos = [(str(i + 1), f"Turno {i + 1} (desde {h:02d}:{m:02d})") for i, (h, m) in enumerate(horas_turno(con))]
    out = {"estacion": est, "patio": patios, "tipo": [(t, t) for t in tipos], "tren": trenes, "cliente": clientes,
           "estado": list(ESTADOS.items()), "turno": turnos}
    if puede(u, "personal"):
        out["usuario"] = [(r[0], f"{r[0]} · {ROLES.get(r[1], r[1])}") for r in con.execute("SELECT nombre, rol FROM usuario ORDER BY nombre")]
    return out
