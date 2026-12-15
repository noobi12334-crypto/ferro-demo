"""Asistente de ayuda. No es IA generativa: busca en los textos de ayuda y consulta el inventario (solo lectura).

No ejecuta acciones ni autoriza movimientos, y cuando no tiene una respuesta segura lo dice.
"""
import math, re, unicodedata

from .ayuda_textos import CAMPOS, PANTALLAS, TAREAS, TERMINOS
from .nucleo import ACCIONES, PERMISOS, ROLES, VISTAS, ReglaError, filas, puede
from .patio import retenciones_activas

def _plano(texto):
    t = unicodedata.normalize("NFKD", str(texto).lower())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in t if not unicodedata.combining(c))))

def _raiz(p):
    """Une singular y plural: carros/carro, trenes/tren, reportes/reporte."""
    if len(p) > 3 and p.endswith("s"):
        p = p[:-1]
    if len(p) > 4 and p.endswith("e") and p[-2] not in "aeiou":
        p = p[:-1]
    return p

# formas distintas de decir lo mismo
SINONIMOS = {
    "mover": "muevo mueve movemos movimiento moviendo acomodar acomodo",
    "crear": "creo crea nuevo nueva agregar agrego anadir anado capturar capturo",
    "cargar": "cargo carga cargado lleno llenar cargaron cargue cargamos",
    "descargar": "descargo descarga descargaron descargue descargamos",
    "liberar": "libero libera liberacion quitar quito desbloquear destrabar soltar",
    "retener": "retengo detener detengo bloquear",
    "retenido": "detenido bloqueado atorado",
    "guia": "ebol bol",
    "clave": "contrasena password contrasenas",
    "carro": "vagon furgon gondola tolva",
    "recibir": "recibo recibe llega llego llegada llegar llegan",
    "despachar": "despacho despacha salio salida",
    "reporte": "informe reportes",
    "telefono": "celular movil android tablet",
    "formar": "armar armo formo arma",
    "pedido": "solicitud pedir pide pidio solicitar",
    "corregir": "correccion corrijo equivoque equivocado equivocada error mal",
}
_CANON = {_raiz(f): _raiz(c) for c, formas in SINONIMOS.items() for f in formas.split()}
VACIAS = {_raiz(p) for p in """como hago hacer puedo puede quiero necesito debo donde que cual cuando es son esta este ese eso el la los las un una
 unos registrar registro anotar anoto apuntar apunto de del al en para por con mi me se lo le y o a si no ya hay favor porfa ayuda ayudame explicame sirve tengo ver dar pone poner sobre
 algo aqui esto como""".split()} - {"ver"}

def _conceptos(texto):
    texto = re.sub(r"\bmal(a)? orden\b", "malorden", _plano(texto))
    texto = re.sub(r"\b(hago|hacer|hacemos) (un|una)\b", "crear", texto)     # «hago una guía» = crear
    out = []
    for p in texto.split():
        r = _raiz(p)
        r = _CANON.get(r, r)
        if r not in VACIAS and len(r) > 1:
            out.append(r)
    return out

def _indice(entradas):
    docs = [set(_conceptos(" ".join(e))) for e in entradas]
    df = {}
    for d in docs:
        for c in d:
            df[c] = df.get(c, 0) + 1
    return docs, {c: math.log(1 + len(docs) / n) for c, n in df.items()}

_TAREAS = _indice([(t["titulo"], t["claves"]) for t in TAREAS])
_TITULOS = [set(_conceptos(t["titulo"])) for t in TAREAS]
GENERICOS = {"crear", "carro", "nuevo"}   # solos no bastan para elegir un tema

def _buscar_tareas(pregunta):
    docs, peso = _TAREAS
    q = set(_conceptos(pregunta))
    puntos = []
    for i, d in enumerate(docs):
        comun = q & d
        if not comun - GENERICOS:
            continue
        p = sum(peso[c] for c in comun) + sum(peso[c] for c in comun & _TITULOS[i])
        puntos.append((p / (1 + 0.15 * len(q - d)), i))
    return sorted(puntos, reverse=True)

def _buscar_termino(pregunta):
    q = f" {_plano(pregunta)} "
    mejor = None
    for palabra, otras, texto in TERMINOS:
        for f in [_plano(x) for x in palabra.split("/") + otras.split(",")]:
            if f and re.search(rf" {re.escape(f)}(e?s)? ", q) and (not mejor or len(f) > mejor[0]):
                mejor = (len(f), palabra, texto)
    return mejor[1:] if mejor else None

def _resp(texto, pasos=(), nota="", botones=(), sugerencias=()):
    return {"texto": texto, "pasos": list(pasos), "nota": nota, "botones": list(botones), "sugerencias": list(sugerencias)[:4]}

def permitida(u, t):
    vista_ok = t["vista"] not in VISTAS or puede(u, VISTAS[t["vista"]]["permiso"])
    return vista_ok and puede(u, t["permiso"])

def _quienes(permiso):
    return ", ".join(n for r, n in ROLES.items() if r in PERMISOS[permiso])

def _boton(t, texto="Llévame ahí"):
    return {"texto": texto, "modulo": t["modulo"], "vista": t["vista"], "accion": t["accion"]}

def _de_tarea(u, t, otras=(), antes=""):
    if permitida(u, t):
        botones, nota = [_boton(t)], t["nota"]
    else:
        botones = []
        nota = f"Tu puesto ({ROLES.get(u['rol'], u['rol'])}) no puede hacer esto. Pídelo a: {_quienes(t['permiso'])}."
    return _resp(antes + t["titulo"] + ":", t["pasos"], nota, botones, [f"¿Cómo {o['titulo'][0].lower()}{o['titulo'][1:]}?" for o in otras])

EJEMPLOS = ["¿Cómo muevo un carro?", "¿Cómo hago una guía?", "¿Por qué está retenido un carro?", "¿Qué es mal orden?"]
_EMERGENCIA = re.compile(r"\b(emergencia|accidente|descarril\w*|derrame|fuga|incendio|fuego|choque|colision\w*|herid\w*|atropell\w*|explosion)\b")
_AUTORIZAR = re.compile(r"\b(autori[zc]\w* .*(mover|movimiento|circula\w*|maniobra|paso|salida|tren)|(permiso|luz verde) .*(circula\w*|mover el tren|maniobra)|semaforo|senal(es|izacion)?|enclavamiento|puede (salir|circular|avanzar) el tren|via libre)\b")

def _carros_mencionados(con, texto):
    plano = _plano(texto)
    vistos, out = set(), []
    for ini, num in re.findall(r"\b([a-z]{1,4}) ?(\d{2,10})\b", plano):
        for c in filas(con, "SELECT * FROM carro WHERE inicial=? AND CAST(numero AS INTEGER)=?", ini.upper(), int(num)):
            if c["id"] not in vistos:
                vistos.add(c["id"]); out.append(c)
    if not out:
        for num in re.findall(r"\b(?:carro|vagon|equipo|el) (\d{3,10})\b", plano):
            for c in filas(con, "SELECT * FROM carro WHERE CAST(numero AS INTEGER)=?", int(num)):
                if c["id"] not in vistos:
                    vistos.add(c["id"]); out.append(c)
    return out[:3]

def _estado_carro(con, c):
    nombre = f"{c['inicial']} {c['numero']}"
    if not c["en_linea"]:
        return f"{nombre} ya no está en línea (salió o fue retirado del inventario). Revisa su historial en Patio → Historial de un carro."
    v = con.execute("SELECT v.*, e.nombre est FROM via v JOIN estacion e ON e.id=v.estacion_id WHERE v.id=?", (c["via_id"] or 0,)).fetchone()
    donde = f"está en la vía {v['codigo']} ({v['nombre']}), {v['est']}" if v else "no tiene vía registrada"
    partes = [f"{nombre} {donde}.", f"Tipo: {c['tipo']}. Va {'cargado' if c['cargado'] else 'vacío'}."]
    if c["mal_orden"]:
        partes.append("Está en mal orden.")
    if c["inspeccion_pendiente"]:
        partes.append("Tiene inspección pendiente.")
    ret = retenciones_activas(con, c["id"])
    if ret:
        partes.append("Retenido por: " + "; ".join(f"{r['nombre'] or r['tipo']} ({r['motivo']})" for r in ret) + ".")
    elif not c["mal_orden"]:
        partes.append("No tiene retenciones.")
    return " ".join(partes)

def _conteos(con):
    n = lambda s: con.execute(s).fetchone()[0]
    base = "SELECT COUNT(*) FROM carro WHERE en_linea=1"
    total, carg, mo = n(base), n(base + " AND cargado=1"), n(base + " AND mal_orden=1")
    ret = n("SELECT COUNT(DISTINCT r.carro_id) FROM retencion r JOIN carro c ON c.id=r.carro_id WHERE r.liberada_en IS NULL AND c.en_linea=1")
    return _resp(f"Ahora hay {total} carros en línea: {carg} cargados y {total - carg} vacíos. En mal orden: {mo}. Con retención: {ret}.",
                 botones=[{"texto": "Ver el patio", "modulo": "patio", "vista": "grafico", "accion": None}])

def responder(con, u, pregunta, pantalla=""):
    pregunta = str(pregunta or "").strip()[:300]
    if not pregunta:
        raise ReglaError("Escribe tu pregunta.", 400)
    q = _plano(pregunta)

    if _EMERGENCIA.search(q):
        return _resp("Si hay una emergencia, detente y avisa de inmediato al personal autorizado siguiendo el procedimiento de "
                     "emergencias de tu institución. Este programa no sirve para atender emergencias ni avisa a nadie.")
    if _AUTORIZAR.search(q):
        return _resp("Ni yo ni este programa autorizamos movimientos, circulación ni maniobras, y no sustituimos las señales ni los "
                     "enclavamientos. Consulta al personal autorizado (despacho o Jefe de Patio). Aquí solo se registra lo que ya fue autorizado.")
    if re.fullmatch(r"(hola|buenos dias|buenas tardes|buenas noches|buenas|que tal)( .{0,15})?", q):
        return _resp("¡Hola! Pregúntame cómo hacer algo, qué significa una palabra o dónde está un carro.", sugerencias=EJEMPLOS)
    if re.fullmatch(r"(muchas )?gracias.*", q):
        return _resp("Con gusto. Si te surge otra duda, aquí estoy.")

    if re.search(r"\b(vacaciones|asistencia|nomina|sueldo|salario|incapacidad)\b", q):
        return _resp("Eso todavía no está en el programa. El control de personal registra solo el catálogo, las habilitaciones, "
                     "los descansos y las tripulaciones.")
    if re.search(r"\b(donde|no (veo|encuentro|aparece)|falta)\b.*\b(control de personal|personal)\b", q):
        return _de_tarea(u, next(t for t in TAREAS if t["id"] == "ubicar_personal"))

    tareas = _buscar_tareas(pregunta)
    como = bool(re.search(r"\b(como|quiero|necesito|pasos|puedo)\b", q))

    carros = _carros_mencionados(con, pregunta)
    if carros:
        estado = " ".join(_estado_carro(con, c) for c in carros)
        if como and tareas and tareas[0][0] >= 2:
            return _de_tarea(u, TAREAS[tareas[0][1]], antes=estado + "\n\n")
        marca = f"{carros[0]['inicial']} {carros[0]['numero']}"
        botones = [{"texto": "Verlo en el inventario", "modulo": "patio", "vista": "patio.inventario", "accion": None, "buscar": marca},
                   {"texto": "Ver su historial", "modulo": "patio", "vista": "patio.historial", "accion": None, "filtros": {"equipo": marca}}]
        return _resp(estado, botones=botones, sugerencias=["¿Cómo muevo un carro?", "¿Cómo libero un carro retenido?"])
    if re.search(r"\b(donde esta|donde quedo|busca)\b.*\b\d{3,}\b", q):
        return _resp("No encontré un carro con ese número. Revisa la inicial y el número, por ejemplo: DEMO 1003.")

    if re.search(r"\bcuant[oa]s\b.*\b(carro|carros|vagon|vagones|cargados|vacios|retenidos|mal orden)\b", q) and not como:
        return _conteos(con)

    pide_significado = re.search(r"\b(que es|que son|que significa|significa|quiere decir|definicion|que es eso de)\b", q)
    termino = _buscar_termino(pregunta)
    if termino and (pide_significado or len(q.split()) <= 2):
        return _resp(f"{termino[0]}: {termino[1]}")

    if re.search(r"\b(esta pantalla|que hago aqui|que puedo hacer aqui|que es esto|no entiendo|como funciona esto|para que sirve esto)\b", q):
        p = PANTALLAS.get(pantalla) or PANTALLAS.get(str(pantalla).split(".")[0])
        if p:
            return _resp(p["que"], p["consejos"])

    if tareas and tareas[0][0] >= 1.5:
        otras = [TAREAS[i] for p, i in tareas[1:4] if p >= tareas[0][0] * 0.6]
        return _de_tarea(u, TAREAS[tareas[0][1]], otras)
    if termino and len(q.split()) <= 6:
        return _resp(f"{termino[0]}: {termino[1]}")
    return _resp("No tengo una respuesta segura para eso. Intenta con otras palabras o elige una pregunta. "
                 "Si es una duda de operación o de seguridad, consulta a tu jefe o al personal autorizado.", sugerencias=EJEMPLOS)

def contenido(u):
    """Lo que la interfaz necesita para mostrar consejos, tarjetas de inicio y ayudas de formulario."""
    return {"pantallas": PANTALLAS, "campos": CAMPOS,
            "tareas": [{**{k: t[k] for k in ("id", "titulo", "modulo", "vista", "accion", "pasos", "nota", "tarjeta")},
                        "permitida": permitida(u, t)} for t in TAREAS]}
