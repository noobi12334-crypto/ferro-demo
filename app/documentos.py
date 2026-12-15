"""Documentación ferroviaria: plantillas, folios, borradores con versiones, firmas internas, emisión y cancelación.

- Las plantillas de demostración viven en el código y están marcadas como «formato interno»: NO son los formatos
  oficiales (OD-14, Carta Porte, etc.). Las plantillas institucionales se importan y quedan en la base con versión.
- Cada documento guarda una copia de los campos de su plantilla: si la plantilla cambia, el documento conserva su estructura.
- Nada se borra: guardar crea una versión nueva; cancelar deja el documento visible como cancelado.
- La firma es una constancia interna de revisión (quién y cuándo), no una firma electrónica con validez legal.
"""
import json
from datetime import datetime, timedelta, timezone
from .nucleo import ROLES, C, ReglaError, accion, actualizar, ahora, filas, fuente, hoy, insertar, una, vista
from . import peligrosos

LEYENDA = ("Documento interno generado por FerroGestión (prototipo). Sin validez oficial ni fiscal. "
           "No sustituye los formatos institucionales ni la Carta Porte.")
TIPOS_CAMPO = ("texto", "area", "fecha", "numero", "tabla")

def local(iso):
    """Fecha y hora guardadas en UTC → hora local del servidor, para mostrar e imprimir."""
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso[:16].replace("T", " ")

def _c(ident, titulo, tipo="texto", columnas=None):
    return {"id": ident, "titulo": titulo, "tipo": tipo, **({"columnas": columnas} if columnas else {})}

CARROS = ["Sec.", "Equipo", "Tipo AAR", "Carga", "STCC", "Peligro", "Guía", "Consignatario"]
SOLICITUD = [_c("solicitante", "Solicitante (área o persona)"), _c("fecha", "Fecha", "fecha"), _c("estacion", "Estación"),
             _c("equipos", "Equipos involucrados", "area"), _c("descripcion", "Descripción de lo que se solicita", "area"),
             _c("prioridad", "Prioridad (normal / urgente)"), _c("observaciones", "Observaciones", "area")]
PLANTILLAS_DEMO = {
    "CONSIST": ("Consist de tren", "tren", [_c("tren", "Tren"), _c("direccion", "Sentido"), _c("ferrocarril", "Entrega a / recibe de"),
        _c("estacion", "Estación"), _c("fecha", "Fecha", "fecha"),
        _c("locomotoras", "Locomotoras", "tabla", ["#", "Equipo", "Papel", "Modelo", "HP"]), _c("carros", "Carros en orden", "tabla", CARROS),
        _c("total", "Total de carros", "numero"), _c("cargados", "Cargados", "numero"), _c("vacios", "Vacíos", "numero"),
        _c("longitud", "Longitud del tren (m)", "numero"), _c("toneladas", "Toneladas brutas", "numero"),
        _c("totales_nota", "Nota sobre los totales", "area"),
        _c("peligrosos", "Aviso de materiales peligrosos", "area"), _c("observaciones", "Observaciones", "area")]),
    "INTERCAMBIO": ("Documentación de intercambio", "tren", [_c("tren", "Tren"), _c("direccion", "Sentido"),
        _c("ferrocarril", "Ferrocarril que entrega / recibe"), _c("estacion", "Punto de intercambio"), _c("fecha", "Fecha", "fecha"),
        _c("hora", "Hora del intercambio"), _c("carros", "Carros", "tabla", CARROS), _c("total", "Total de carros", "numero"),
        _c("discrepancias", "Discrepancias encontradas (físico contra documento)", "area"), _c("observaciones", "Observaciones", "area")]),
    "OD14": ("Lista de trabajo de patio", "estacion", [_c("estacion", "Estación"), _c("fecha", "Fecha", "fecha"), _c("turno", "Turno"),
        _c("trabajos", "Trabajos", "tabla", ["#", "Equipo", "De vía", "A vía", "Trabajo", "Cliente", "Hecho (sí/no)"]),
        _c("observaciones", "Observaciones", "area")]),
    "INVENTARIO": ("Reporte de inventario de estación", "estacion", [_c("estacion", "Estación"), _c("fecha", "Fecha", "fecha"),
        _c("carros", "Carros en línea", "tabla", ["Vía", "Pos.", "Equipo", "Tipo AAR", "Carga", "Mal orden", "Retenciones"]),
        _c("total", "Total de carros", "numero"), _c("diferencias", "Diferencias contra la toma física", "area")]),
    "TURNO_INICIO": ("Reporte de inicio de turno", "estacion", [_c("estacion", "Estación"), _c("fecha", "Fecha", "fecha"), _c("turno", "Turno"),
        _c("resumen", "Situación al recibir", "tabla", ["Concepto", "Cantidad"]),
        _c("pendientes", "Movimientos pendientes", "tabla", ["#", "Equipo", "De vía", "A vía", "Estado"]),
        _c("recibe", "Recibe el turno"), _c("observaciones", "Observaciones", "area")]),
    "TURNO_CIERRE": ("Reporte de cierre de turno", "estacion", [_c("estacion", "Estación"), _c("fecha", "Fecha", "fecha"), _c("turno", "Turno"),
        _c("resumen", "Situación al entregar", "tabla", ["Concepto", "Cantidad"]),
        _c("hechos", "Movimientos confirmados en las últimas 12 horas", "tabla", ["Hora", "Equipo", "Hecho", "De", "A"]),
        _c("pendientes", "Movimientos pendientes", "tabla", ["#", "Equipo", "De vía", "A vía", "Estado"]),
        _c("entrega", "Entrega el turno"), _c("observaciones", "Observaciones", "area")]),
    "TICKET": ("Ticket de báscula", "pesaje", [_c("folio_ticket", "Folio del ticket"), _c("fecha", "Fecha y hora"), _c("bascula", "Báscula"),
        _c("equipo", "Equipo"), _c("bruto", "Peso bruto (kg)", "numero"), _c("tara", "Tara (kg)", "numero"), _c("neto", "Peso neto (kg)", "numero"),
        _c("guia", "Guía"), _c("documentado", "Peso según guía (kg)", "numero"), _c("resultado", "Resultado"),
        _c("valido", "Válido para cobro"), _c("observaciones", "Observaciones", "area")]),
    "INSPECCION": ("Reporte de inspección", "inspeccion", [_c("inspeccion", "Inspección #"), _c("fecha", "Fecha y hora"), _c("equipo", "Equipo"),
        _c("tipo", "Tipo de inspección"), _c("resultado", "Resultado"), _c("puntos", "Puntos revisados", "tabla", ["Punto", "Estado"]),
        _c("observaciones", "Observaciones", "area"), _c("fotos", "Fotos en el sistema", "numero")]),
    "INCIDENCIA": ("Reporte de incidencia", None, [_c("fecha", "Fecha", "fecha"), _c("hora", "Hora"), _c("estacion", "Estación"), _c("lugar", "Lugar (vía, km)"),
        _c("equipos", "Equipos involucrados", "area"), _c("descripcion", "Qué pasó", "area"), _c("acciones", "Acciones tomadas", "area"),
        _c("avisado", "A quién se avisó"), _c("observaciones", "Observaciones", "area")]),
    "SOL_VACIO": ("Solicitud de equipo vacío", None, [_c("cliente", "Cliente"), _c("estacion", "Estación"), _c("tipo_carro", "Tipo de carro"),
        _c("cantidad", "Cantidad", "numero"), _c("fecha_requerida", "Fecha requerida", "fecha"), _c("mercancia", "Mercancía a cargar"),
        _c("observaciones", "Observaciones", "area")]),
    "SOL_SERVICIO": ("Solicitud de servicio", None, SOLICITUD),
    "SOL_CONFRONTA": ("Solicitud de confronta", None, SOLICITUD),
    "SOL_VERIFICACION": ("Solicitud de verificación de carga", None, SOLICITUD),
    "SOL_DIVERSOS": ("Solicitud de servicios diversos", None, SOLICITUD),
}

# ---------------------------------------------------------------- plantillas
def plantillas(con):
    """{codigo: {nombre, auto, campos, origen, version}}; la institucional (más reciente) reemplaza a la de demostración."""
    out = {k: {"codigo": k, "nombre": n + " (formato interno de demostración)", "auto": a, "campos": c, "origen": "demostración", "version": 1}
           for k, (n, a, c) in PLANTILLAS_DEMO.items()}
    for p in filas(con, "SELECT * FROM doc_plantilla p WHERE activa=1 AND version=(SELECT MAX(version) FROM doc_plantilla q WHERE q.codigo=p.codigo)"):
        out[p["codigo"]] = {"codigo": p["codigo"], "nombre": p["nombre"], "auto": PLANTILLAS_DEMO.get(p["codigo"], (0, None))[1],
                            "campos": json.loads(p["campos"]), "origen": "institucional", "version": p["version"]}
    return out

@fuente("plantillas_doc")
def _plantillas_doc(con):
    return [(k, p["nombre"]) for k, p in sorted(plantillas(con).items(), key=lambda x: x[1]["nombre"])]

def leer_campos(texto):
    """Una línea por campo: «Etiqueta | tipo»; para tablas: «Etiqueta | tabla: Col 1, Col 2»."""
    campos, vistos = [], set()
    for n, linea in enumerate(l.strip() for l in texto.splitlines()):
        if not linea or linea.startswith("#"):
            continue
        titulo, _, tipo = (x.strip() for x in linea.partition("|"))
        tipo, _, cols = (x.strip() for x in (tipo or "texto").partition(":"))
        tipo = tipo.lower()
        if not titulo or tipo not in TIPOS_CAMPO:
            raise ReglaError(f"Línea {n + 1}: usa «Etiqueta | tipo» con tipo {', '.join(TIPOS_CAMPO)}.", 400)
        ident = "".join(ch if ch.isalnum() else "_" for ch in titulo.lower())[:40].strip("_") or f"campo_{n + 1}"
        while ident in vistos:
            ident += "_"
        vistos.add(ident)
        columnas = [x.strip() for x in cols.split(",") if x.strip()] if tipo == "tabla" else None
        if tipo == "tabla" and not columnas:
            raise ReglaError(f"Línea {n + 1}: una tabla necesita sus columnas: «Etiqueta | tabla: Col 1, Col 2».", 400)
        campos.append(_c(ident, titulo[:120], tipo, columnas))
    if not campos:
        raise ReglaError("La plantilla no tiene campos.", 400)
    if len(campos) > 80:
        raise ReglaError("Máximo 80 campos por plantilla.", 400)
    return campos

@accion("documentos", "importar_plantilla", "Importar plantilla institucional", "maestros",
        [C("codigo", "Código (ej. OD14)", req=True), C("nombre", "Nombre del formato", req=True),
         C("campos", "Campos: uno por línea, «Etiqueta | tipo» (texto, area, fecha, numero, tabla: Col 1, Col 2)", "area", True)],
        "Si el código ya existe se crea una versión nueva; los documentos anteriores conservan su estructura.")
def importar_plantilla(con, u, d):
    codigo = "".join(ch for ch in d["codigo"].upper() if ch.isalnum() or ch == "_")[:20]
    if not codigo:
        raise ReglaError("Código no válido: usa letras, números o guion bajo.", 400)
    campos = leer_campos(d["campos"])
    version = (con.execute("SELECT MAX(version) FROM doc_plantilla WHERE codigo=?", (codigo,)).fetchone()[0] or 0) + 1
    insertar(con, "doc_plantilla", {"codigo": codigo, "nombre": d["nombre"], "campos": json.dumps(campos, ensure_ascii=False), "version": version,
                                    "activa": 1, "creada_por": u["nombre"], "creada_en": ahora()})
    return {"mensaje": f"Plantilla {codigo} versión {version} guardada con {len(campos)} campos."}

@vista("documentos", "plantillas", "Plantillas", permiso="documentos",
       nota="Las de demostración son formatos internos de ejemplo. Importa el formato institucional para reemplazarlas.")
def ver_plantillas(con, f):
    return [{"Código": k, "Nombre": p["nombre"], "Origen": p["origen"], "Versión": p["version"],
             "Autollenado desde": {"tren": "un tren (#)", "pesaje": "un ticket de báscula (folio)", "inspeccion": "una inspección (#)",
                                   "estacion": "una estación (código)"}.get(p["auto"], "—"),
             "Campos": ", ".join(c["titulo"] for c in p["campos"])[:200]}
            for k, p in sorted(plantillas(con).items())]

# ---------------------------------------------------------------- autollenado
def _desde_tren(con, ref):
    t = una(con, "SELECT t.*, e.codigo est FROM tren t LEFT JOIN estacion e ON e.id=t.estacion_id WHERE t.id=?",
            _numero(ref, "tren"), error="No existe ese tren.")
    carros = filas(con, "SELECT * FROM tren_carro WHERE tren_id=? ORDER BY secuencia", t["id"])
    filas_ = [[str(x["secuencia"]), f"{x['inicial']} {x['numero']}", x["tipo_aar"] or "", "Cargado" if x["cargado"] else "Vacío", x["stcc"] or "",
               peligrosos.etiqueta(peligrosos.peligro_de(con, x["stcc"])) if x["cargado"] else "", x["guia_numero"] or "", x["consignatario"] or ""]
              for x in carros]
    malos, avisos = peligrosos.revisar_tren(con, t["id"])
    from .locomotoras import totales
    tot = totales(con, t["id"])
    return {"locomotoras": [[str(i), l["equipo"], l["papel"], l["modelo"], str(l["hp"] or "")] for i, l in enumerate(tot["lista_locomotoras"], 1)],
            "longitud": str(tot["longitud_m"]), "toneladas": str(tot["toneladas_brutas"]),
            "totales_nota": " ".join((["Totales parciales: " + "; ".join(tot["faltan"]) + "."] if tot["parcial"] else []) + tot["avisos"]),
            "tren": f"#{t['id']} {t['identificacion']}", "direccion": t["direccion"], "ferrocarril": t["ferrocarril"] or "", "estacion": t["est"] or "",
            "fecha": hoy(), "carros": filas_, "total": str(len(carros)), "cargados": str(sum(1 for x in carros if x["cargado"])),
            "vacios": str(sum(1 for x in carros if not x["cargado"])), "peligrosos": peligrosos.texto_revision(malos, avisos).strip()}

def _desde_pesaje(con, ref):
    p = una(con, "SELECT p.*, c.inicial, c.numero, b.codigo bas FROM pesaje p JOIN carro c ON c.id=p.carro_id JOIN bascula b ON b.id=p.bascula_id WHERE p.folio=?",
            ref.strip().upper(), error="No existe un ticket con ese folio.")
    return {"folio_ticket": p["folio"], "fecha": local(p["creado_en"]), "bascula": p["bas"], "equipo": f"{p['inicial']} {p['numero']}",
            "bruto": str(p["bruto_kg"]), "tara": str(p["tara_kg"]), "neto": str(p["neto_kg"]), "guia": p["guia_numero"] or "",
            "documentado": str(p["peso_documentado_kg"] or ""), "resultado": p["resultado"].replace("_", " "), "valido": "Sí" if p["valido"] else "No",
            "observaciones": " ".join(x for x in (p["observaciones"], p["nota"]) if x)}

def _desde_inspeccion(con, ref):
    from .inspeccion import PUNTOS, TIPOS
    i = una(con, "SELECT i.*, c.inicial, c.numero FROM inspeccion i JOIN carro c ON c.id=i.carro_id WHERE i.id=?",
            _numero(ref, "inspección"), error="No existe esa inspección.")
    puntos = json.loads(i["puntos"] or "{}")
    estado = {"bien": "Bien", "falla": "Falla", "na": "No aplica"}
    return {"inspeccion": str(i["id"]), "fecha": local(i["creada_en"]), "equipo": f"{i['inicial']} {i['numero']}",
            "tipo": dict(TIPOS).get(i["tipo"], i["tipo"]), "resultado": "Con falla" if i["resultado"] == "falla" else "Sin fallas",
            "puntos": [[t, estado.get(puntos.get(k), "")] for k, t in PUNTOS], "observaciones": i["nota"] or "",
            "fotos": str(con.execute("SELECT COUNT(*) FROM inspeccion_foto WHERE inspeccion_id=?", (i["id"],)).fetchone()[0])}

def _desde_estacion(con, ref):
    e = una(con, "SELECT * FROM estacion WHERE UPPER(codigo)=?", ref.strip().upper(), error="No existe una estación con ese código.")
    carros = filas(con, """SELECT c.*, v.codigo via FROM carro c JOIN via v ON v.id=c.via_id WHERE v.estacion_id=? AND c.en_linea=1
                           ORDER BY v.codigo, c.posicion""", e["id"])
    from .patio import retenciones_activas
    inventario = [[c["via"], str(c["posicion"]), f"{c['inicial']} {c['numero']}", c["tipo_aar"] or "", "Cargado" if c["cargado"] else "Vacío",
                   "Sí" if c["mal_orden"] else "", ", ".join(r["nombre"] or r["tipo"] for r in retenciones_activas(con, c["id"]))] for c in carros]
    pend = filas(con, """SELECT m.id, m.estado, m.tipo, c.inicial, c.numero, o.codigo o, d.codigo d, cl.nombre cli FROM movimiento m
                         JOIN carro c ON c.id=m.carro_id LEFT JOIN via o ON o.id=m.origen_id LEFT JOIN via d ON d.id=m.destino_id
                         LEFT JOIN cliente cl ON cl.id=m.cliente_id
                         WHERE m.estado='programado' AND (o.estacion_id=? OR d.estacion_id=?) ORDER BY m.id""", e["id"], e["id"])
    desde = (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat(timespec="seconds")
    hechos = filas(con, """SELECT m.*, c.inicial, c.numero, o.codigo o, d.codigo d FROM movimiento m JOIN carro c ON c.id=m.carro_id
                           LEFT JOIN via o ON o.id=m.origen_id LEFT JOIN via d ON d.id=m.destino_id
                           WHERE m.estado='confirmado' AND m.fecha_evento>=? AND (o.estacion_id=? OR d.estacion_id=?) ORDER BY m.fecha_evento""",
                   desde, e["id"], e["id"])
    resumen = [["Carros en línea", str(len(carros))], ["Cargados", str(sum(1 for c in carros if c["cargado"]))],
               ["Vacíos", str(sum(1 for c in carros if not c["cargado"]))], ["Mal orden", str(sum(1 for c in carros if c["mal_orden"]))],
               ["Con inspección pendiente", str(sum(1 for c in carros if c["inspeccion_pendiente"]))], ["Movimientos pendientes", str(len(pend))]]
    return {"estacion": f"{e['codigo']} · {e['nombre']}", "fecha": hoy(), "carros": inventario, "total": str(len(carros)), "resumen": resumen,
            "pendientes": [[str(m["id"]), f"{m['inicial']} {m['numero']}", m["o"] or "", m["d"] or "", m["estado"]] for m in pend],
            "hechos": [[local(m["fecha_evento"])[11:], f"{m['inicial']} {m['numero']}", m["tipo"], m["o"] or "", m["d"] or ""] for m in hechos],
            "trabajos": [[str(i), f"{m['inicial']} {m['numero']}", m["o"] or "", m["d"] or "", m["tipo"], m["cli"] or "", ""] for i, m in enumerate(pend, 1)]}

def _numero(ref, que):
    try:
        return int(str(ref).strip().lstrip("#"))
    except ValueError:
        raise ReglaError(f"Escribe el número de {que} (por ejemplo 12).", 400)

AUTOLLENADO = {"tren": _desde_tren, "pesaje": _desde_pesaje, "inspeccion": _desde_inspeccion, "estacion": _desde_estacion}

# ---------------------------------------------------------------- validación de datos
def limpiar_datos(campos, datos):
    if not isinstance(datos, dict):
        raise ReglaError("Los datos del documento llegaron dañados.", 400)
    out = {}
    for c in campos:
        v = datos.get(c["id"], [] if c["tipo"] == "tabla" else "")
        if c["tipo"] == "tabla":
            if not isinstance(v, list) or len(v) > 500:
                raise ReglaError(f"La tabla «{c['titulo']}» no es válida (máximo 500 renglones).", 400)
            n = len(c["columnas"])
            renglones = []
            for r in v:
                if not isinstance(r, list) or len(r) != n or any(len(str(x)) > 300 for x in r):
                    raise ReglaError(f"Un renglón de «{c['titulo']}» no es válido.", 400)
                if any(str(x).strip() for x in r):
                    renglones.append([str(x).strip() for x in r])
            out[c["id"]] = renglones
            continue
        v = str(v if v is not None else "").strip()
        if len(v) > (5000 if c["tipo"] == "area" else 300):
            raise ReglaError(f"Demasiado largo: {c['titulo']}.", 400)
        if v and c["tipo"] == "fecha":
            try:
                datetime.strptime(v, "%Y-%m-%d")
            except ValueError:
                raise ReglaError(f"Fecha no válida en «{c['titulo']}» (usa AAAA-MM-DD).", 400)
        if v and c["tipo"] == "numero":
            try:
                float(v.replace(",", ""))
            except ValueError:
                raise ReglaError(f"«{c['titulo']}» debe ser un número.", 400)
        out[c["id"]] = v
    return out

# ---------------------------------------------------------------- documentos
def _doc(con, ident):
    return una(con, "SELECT * FROM documento WHERE id=?", ident, error="Documento inexistente.")

def _version(con, doc, datos, u, motivo, estado):
    v = doc["version"] + 1 if doc else 1
    insertar(con, "documento_version", {"documento_id": doc["id"] if doc else None, "version": v, "datos": json.dumps(datos, ensure_ascii=False),
                                        "estado": estado, "cambio_por": u["nombre"], "cambio_en": ahora(), "motivo": motivo})
    return v

@accion("documentos", "nuevo", "Nuevo documento", "documentos",
        [C("plantilla", "Tipo de documento", req=True, opciones="plantillas_doc"),
         C("referencia", "Referencia para autollenar (tren #, folio de ticket, inspección # o código de estación)"),
         C("titulo", "Título o asunto (opcional)")],
        "Se crea como borrador con folio. Si el tipo admite autollenado y escribes la referencia, se llena con los datos del sistema.")
def nuevo(con, u, d):
    p = plantillas(con).get(d["plantilla"])
    if not p:
        raise ReglaError("Ese tipo de documento no existe.", 400)
    datos = {}
    ref = (d.get("referencia") or "").strip()
    if ref:
        if not p["auto"]:
            raise ReglaError("Este tipo de documento no se llena solo: deja vacía la referencia y captúralo.", 400)
        datos = AUTOLLENADO[p["auto"]](con, ref)
    datos = limpiar_datos(p["campos"], datos)
    anio = hoy()[:4]
    n = con.execute("SELECT COUNT(*) FROM documento WHERE plantilla=? AND folio LIKE ?", (p["codigo"], f"{p['codigo']}-{anio}-%")).fetchone()[0] + 1
    folio = f"{p['codigo']}-{anio}-{n:05d}"
    did = insertar(con, "documento", {"folio": folio, "plantilla": p["codigo"], "plantilla_nombre": p["nombre"], "plantilla_version": p["version"],
        "campos": json.dumps(p["campos"], ensure_ascii=False), "titulo": d.get("titulo") or p["nombre"], "referencia": ref or None,
        "estado": "borrador", "version": 1, "datos": json.dumps(datos, ensure_ascii=False), "creado_por": u["nombre"], "creado_en": ahora(),
        "actualizado_en": ahora()})
    insertar(con, "documento_version", {"documento_id": did, "version": 1, "datos": json.dumps(datos, ensure_ascii=False), "estado": "borrador",
                                        "cambio_por": u["nombre"], "cambio_en": ahora(), "motivo": "Creación" + (f" (autollenado desde {ref})" if ref else "")})
    return {"mensaje": f"Documento {folio} creado como borrador.", "documento": did}

@accion("documentos", "guardar", "Guardar cambios", "documentos",
        [C("id", "Documento", "entero", True, valor="oculto"), C("datos", "Datos", "area", True), C("motivo", "Motivo del cambio")], oculta=True)
def guardar(con, u, d):
    doc = _doc(con, d["id"])
    if doc["estado"] != "borrador":
        raise ReglaError("Solo un borrador se puede editar. Si está emitido, reábrelo con un motivo.")
    try:
        datos = json.loads(d["datos"])
    except ValueError:
        raise ReglaError("Los datos del documento llegaron dañados.", 400)
    datos = limpiar_datos(json.loads(doc["campos"]), datos)
    if datos == json.loads(doc["datos"]):
        return {"mensaje": "No hay cambios que guardar."}
    v = _version(con, doc, datos, u, d.get("motivo") or "Edición", "borrador")
    actualizar(con, "documento", doc["id"], {"datos": json.dumps(datos, ensure_ascii=False), "version": v, "actualizado_en": ahora()})
    return {"mensaje": f"{doc['folio']}: versión {v} guardada.", "documento": doc["id"]}

@accion("documentos", "emitir", "Emitir documento", "documentos", [C("id", "Documento", "entero", True, valor="oculto")], oculta=True)
def emitir(con, u, d):
    doc = _doc(con, d["id"])
    if doc["estado"] != "borrador":
        raise ReglaError("Solo se emite un borrador.")
    datos = json.loads(doc["datos"])
    if not any(v for v in datos.values()):
        raise ReglaError("El documento está vacío: captura al menos un dato antes de emitirlo.")
    v = _version(con, doc, datos, u, "Emisión", "emitido")
    actualizar(con, "documento", doc["id"], {"estado": "emitido", "version": v, "emitido_por": u["nombre"], "emitido_en": ahora(), "actualizado_en": ahora()})
    return {"mensaje": f"{doc['folio']} emitido (versión {v}). Ya no se puede editar; para corregirlo hay que reabrirlo con un motivo.",
            "documento": doc["id"]}

@accion("documentos", "firmar", "Firmar de revisado", "documentos",
        [C("id", "Documento", "entero", True, valor="oculto"), C("nota", "Nota (opcional)")], oculta=True)
def firmar(con, u, d):
    doc = _doc(con, d["id"])
    if doc["estado"] != "emitido":
        raise ReglaError("Solo se firma un documento emitido.")
    if con.execute("SELECT 1 FROM documento_firma WHERE documento_id=? AND version=? AND nombre=?", (doc["id"], doc["version"], u["nombre"])).fetchone():
        raise ReglaError("Ya firmaste esta versión.")
    insertar(con, "documento_firma", {"documento_id": doc["id"], "version": doc["version"], "nombre": u["nombre"],
                                      "puesto": ROLES.get(u["rol"], u["rol"]), "firmado_en": ahora(), "nota": d.get("nota")})
    return {"mensaje": f"Firmaste {doc['folio']} versión {doc['version']} (constancia interna de revisión).", "documento": doc["id"]}

@accion("documentos", "reabrir", "Reabrir para corregir", "documentos",
        [C("id", "Documento", "entero", True, valor="oculto"), C("motivo", "Motivo de la corrección", req=True)], oculta=True)
def reabrir(con, u, d):
    doc = _doc(con, d["id"])
    if doc["estado"] != "emitido":
        raise ReglaError("Solo se reabre un documento emitido.")
    v = _version(con, doc, json.loads(doc["datos"]), u, "Reabierto: " + d["motivo"], "borrador")
    actualizar(con, "documento", doc["id"], {"estado": "borrador", "version": v, "actualizado_en": ahora()})
    return {"mensaje": f"{doc['folio']} vuelve a borrador (versión {v}). Las firmas anteriores quedan en el historial; habrá que firmar de nuevo.",
            "documento": doc["id"]}

@accion("documentos", "cancelar", "Cancelar documento", "documentos",
        [C("id", "Documento", "entero", True, valor="oculto"), C("motivo", "Motivo de la cancelación", req=True)], oculta=True)
def cancelar(con, u, d):
    doc = _doc(con, d["id"])
    if doc["estado"] == "cancelado":
        raise ReglaError("El documento ya está cancelado.")
    v = _version(con, doc, json.loads(doc["datos"]), u, "Cancelado: " + d["motivo"], "cancelado")
    actualizar(con, "documento", doc["id"], {"estado": "cancelado", "version": v, "actualizado_en": ahora()})
    return {"mensaje": f"{doc['folio']} cancelado. Se conserva con su historial; el folio no se reutiliza.", "documento": doc["id"]}

ESTADOS = {"borrador": "Borrador", "emitido": "Emitido", "cancelado": "Cancelado"}

@vista("documentos", "documentos", "Documentos", permiso="documentos",
       filtros=[C("plantilla", "Tipo", opciones="plantillas_doc"), C("estado", "Estado", opciones=list(ESTADOS.items())), C("texto", "Folio, título o referencia")],
       fila=[("ver_doc", "Abrir")], nota="Abre un documento para editarlo, emitirlo, firmarlo o imprimirlo.")
def documentos(con, f):
    sql, args = "SELECT * FROM documento WHERE 1=1", []
    if f.get("plantilla"):
        sql += " AND plantilla=?"; args.append(f["plantilla"])
    if f.get("estado"):
        sql += " AND estado=?"; args.append(f["estado"])
    if f.get("texto"):
        q = "%" + f["texto"].strip().upper() + "%"
        sql += " AND (UPPER(folio) LIKE ? OR UPPER(titulo) LIKE ? OR UPPER(COALESCE(referencia,'')) LIKE ?)"; args += [q, q, q]
    out = []
    for doc in filas(con, sql + " ORDER BY id DESC LIMIT 500", *args):
        firmas = con.execute("SELECT COUNT(*) FROM documento_firma WHERE documento_id=? AND version=?", (doc["id"], doc["version"])).fetchone()[0]
        out.append({"_id": doc["id"], "Folio": doc["folio"], "Tipo": doc["plantilla_nombre"], "Título": doc["titulo"], "Referencia": doc["referencia"] or "",
                    "Estado": ESTADOS.get(doc["estado"], doc["estado"]), "Versión": doc["version"], "Firmas": firmas,
                    "Actualizado": local(doc["actualizado_en"]), "Registró": doc["creado_por"]})
    return {"filas": out, "resumen": [("Documentos", len(out)), ("Borradores", sum(r["Estado"] == "Borrador" for r in out)),
                                      ("Emitidos", sum(r["Estado"] == "Emitido" for r in out))]}

def detalle(con, ident):
    doc = _doc(con, ident)
    return {"id": doc["id"], "folio": doc["folio"], "titulo": doc["titulo"], "tipo": doc["plantilla_nombre"], "plantilla": doc["plantilla"],
            "plantilla_version": doc["plantilla_version"], "estado": doc["estado"], "version": doc["version"], "referencia": doc["referencia"] or "",
            "campos": json.loads(doc["campos"]), "datos": json.loads(doc["datos"]), "creado_por": doc["creado_por"],
            "creado_en": local(doc["creado_en"]), "emitido_por": doc["emitido_por"] or "",
            "emitido_en": local(doc["emitido_en"] or ""), "leyenda": LEYENDA,
            "firmas": [{"version": x["version"], "nombre": x["nombre"], "puesto": x["puesto"], "en": local(x["firmado_en"]),
                        "nota": x["nota"] or ""} for x in filas(con, "SELECT * FROM documento_firma WHERE documento_id=? ORDER BY id", doc["id"])],
            "versiones": [{"version": x["version"], "estado": x["estado"], "por": x["cambio_por"], "en": local(x["cambio_en"]),
                           "motivo": x["motivo"] or ""} for x in filas(con, "SELECT * FROM documento_version WHERE documento_id=? ORDER BY version DESC", doc["id"])]}
