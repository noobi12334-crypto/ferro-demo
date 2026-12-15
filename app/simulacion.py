"""Simulador: modo práctica con una base propia por persona, separada de la operación real.

- La base de práctica vive en «simulacion/<base>-<usuario>.db», junto a la real, y se crea con los datos FICTICIOS de
  demostración (nunca es una copia de la base real). Lleva la marca «es_simulacion»; si un archivo en esa ruta no la
  tiene, no se toca.
- El servidor decide la base en cada petición según la sesión: lo que se hace en práctica no puede escribir en la real.
- Seguridad y Utilerías (usuarios, bitácora, respaldos, restauración) no se usan en práctica.
- Los ejercicios se revisan contra lo registrado en la base de práctica después de «Empezar».
"""
import json
import os
import random
import secrets
from pathlib import Path
from . import db, edi
from .nucleo import ACCIONES, C, ReglaError, accion, ahora, filas, parametro, transaccion, vista

MARCA = "es_simulacion"
MODULOS_FUERA = {"seguridad", "utilerias"}

def ruta_real(ruta_db):
    return Path(ruta_db or os.environ.get("FERRO_DB", "ferro2.db")).resolve()

def ruta_practica(ruta_db, nombre):
    real = ruta_real(ruta_db)
    seguro = "".join(ch for ch in nombre.lower() if ch.isalnum() or ch in "-_")[:40] or "usuario"
    ruta = real.parent / "simulacion" / f"{real.stem}-{seguro}.db"
    if ruta.resolve() == real:
        raise ReglaError("La base de práctica no puede ser la real.", 500)
    return ruta

def es_practica(con):
    try:
        return parametro(con, MARCA) == "1"
    except Exception:
        return False

ESQUEMA = """CREATE TABLE IF NOT EXISTS sim_ejercicio(id INTEGER PRIMARY KEY, iniciado_en TEXT NOT NULL, base TEXT NOT NULL,
  completado_en TEXT, intentos INTEGER NOT NULL DEFAULT 0, detalle TEXT);"""

def abrir(ruta_db, nombre):
    """Conexión a la base de práctica de esa persona; la crea con datos ficticios si no existe."""
    ruta = ruta_practica(ruta_db, nombre)
    nueva = not ruta.exists()
    ruta.parent.mkdir(exist_ok=True)
    con = db.conectar(ruta)
    try:
        if nueva:
            db.inicializar(con, secrets.token_urlsafe(16))       # los usuarios de la base de práctica no se usan para entrar
            with transaccion(con):
                con.execute("INSERT INTO parametro(clave, valor) VALUES (?, '1')", (MARCA,))
                con.execute("UPDATE parametro SET valor='PRÁCTICA · ' || valor WHERE clave='ferrocarril_nombre'")
        elif not es_practica(con):
            raise ReglaError("Hay un archivo en la carpeta de práctica que no es una base de práctica; no se usará.", 500)
        else:
            db.inicializar(con, secrets.token_urlsafe(16))       # solo aplica migraciones
        con.executescript(ESQUEMA)
        return con
    except Exception:
        con.close()
        raise

def reiniciar(ruta_db, nombre):
    ruta = ruta_practica(ruta_db, nombre)
    if ruta.exists():
        con = db.conectar(ruta)
        try:
            if not es_practica(con):
                raise ReglaError("Ese archivo no es una base de práctica; no se borra.", 500)
        finally:
            con.close()
        for extra in ("", "-wal", "-shm", "-journal"):
            Path(str(ruta) + extra).unlink(missing_ok=True)
    abrir(ruta_db, nombre).close()

def exigir_practica(con):
    if not es_practica(con):
        raise ReglaError("Esto solo funciona en modo práctica (botón «🎓 Practicar»).")

# ---------------------------------------------------------------- llegada simulada de un 418
@accion("simulacion", "llegada_418", "Simular la llegada de un tren (418)", "ver",
        [C("con_errores", "Que traiga errores (para practicar correcciones)", "casilla")],
        "Un socio ficticio envía un consist anticipado 418. Llega al Centro EDI como cualquier mensaje, solo en tu base de práctica.")
def llegada_418(con, u, d):
    exigir_practica(con)
    socio = con.execute("SELECT scac FROM ferrocarril WHERE scac<>? ORDER BY scac", (parametro(con, "ferrocarril_scac"),)).fetchone()
    est = con.execute("SELECT * FROM estacion WHERE splc IS NOT NULL ORDER BY id").fetchone()
    if not socio or not est:
        raise ReglaError("La base de práctica no tiene un socio o una estación con SPLC.")
    usados = {r["numero"] for r in filas(con, "SELECT numero FROM carro WHERE inicial=?", socio["scac"])}
    numeros = random.sample([str(n) for n in range(7000, 8000) if str(n) not in usados], 3)
    cuerpo = [edi.seg("BAX", e1=est["splc"], e2="T", e3="139", e4=ahora()[:10].replace("-", ""), e5="1500", e6=f"PRA{numeros[0]}", e7=est["splc"]),
              edi.seg("W1", e1="CUT")]
    for i, n in enumerate(numeros, 1):
        cuerpo.append(edi.seg("W2", e1=socio["scac"], e2=n, e4="RR", e5="E", e6="0", e14=str(i), e15="C113"))
    if d.get("con_errores"):
        cuerpo.append(cuerpo[-1])                                # el último carro viene repetido
    control = random.randint(100000, 999999)
    texto = edi.sobre(socio["scac"], parametro(con, "ferrocarril_scac"), control, "IC", [("418", cuerpo)])
    if d.get("con_errores"):
        texto = texto.replace(f"SE*{len(cuerpo) + 2}*", f"SE*{len(cuerpo) + 9}*", 1)       # conteo de segmentos equivocado
    r = ACCIONES["edi.recibir"]["fn"](con, u, {"mensaje": texto})
    return {"mensaje": f"Llegó un 418 de práctica de {socio['scac']} con los carros {', '.join(numeros)}. " + r["mensaje"], "ir": r["ir"]}

# ---------------------------------------------------------------- ejercicios
TABLAS = ("movimiento", "tren", "mensaje_edi", "pesaje", "retencion", "documento", "inspeccion")

def _desde(base, tabla):
    return base.get(tabla, 0)

def _hay(con, base, tabla, donde, *args):
    return con.execute(f"SELECT COUNT(*) FROM {tabla} WHERE id>? AND {donde}", (_desde(base, tabla), *args)).fetchone()[0]

def _doc(plantilla):
    return lambda con, b: (_hay(con, b, "documento", "plantilla=? AND estado='emitido'", plantilla),
                           "Falta emitir el documento (guardar no basta: hay que presionar «Emitir»).")

EJERCICIOS = [
    (1, "Mover un carro de vía", "Movimientos de patio",
     ["En «Patio y Mesa de Carros», abre el patio gráfico.", "Arrastra un carro a otra vía y confirma el movimiento (no solo simular)."],
     lambda con, b: (_hay(con, b, "movimiento", "estado='confirmado'"), "Todavía no hay un movimiento confirmado.")),
    (2, "Formar un tren de salida", "Formación de trenes",
     ["En «Camino e intercambios», usa «Armar tren con iconos» o «Formar tren de salida desde una vía».", "Incluye al menos 3 carros."],
     lambda con, b: (_hay(con, b, "tren", "direccion='salida' AND (SELECT COUNT(*) FROM tren_carro x WHERE x.tren_id=tren.id)>=3"),
                     "No hay un tren de salida nuevo con 3 carros o más.")),
    (3, "Recibir un tren de intercambio", "Recepción de trenes",
     ["En «Simulador», presiona «Simular la llegada de un tren (418)» sin errores.", "Revisa el mensaje en el Centro EDI.",
      "En «Camino e intercambios», recibe el consist anticipado en una vía (los carros son nuevos: indica su longitud)."],
     lambda con, b: (_hay(con, b, "tren", "direccion='entrada' AND estado='recibido'"), "El tren anticipado aún no se recibe en una vía.")),
    (4, "Atender un 418 con errores", "Errores EDI",
     ["En «Simulador», presiona «Simular la llegada de un tren (418)» marcando «Que traiga errores».",
      "Abre el mensaje, lee cada error y su sugerencia.", "Presiona «Crear corrección», corrige el texto y escribe el motivo."],
     lambda con, b: (_hay(con, b, "mensaje_edi", "direccion='entrante' AND estado='correccion'"), "No hay una corrección de un mensaje entrante.")),
    (5, "Enviar un 418 con autorización", "Intercambios electrónicos",
     ["Genera el 418 de un tren de salida («Generar 418»).", "Autorízalo y márcalo como enviado con un folio de prueba."],
     lambda con, b: (_hay(con, b, "mensaje_edi", "direccion='saliente' AND estado NOT IN ('pendiente_autorizacion','listo','con_errores','autorizado','reemplazado')"),
                     "No hay un 418 saliente marcado como enviado.")),
    (6, "Detectar un sobrepeso", "Pesajes y sobrepesos",
     ["En «Básculas», registra un pesaje con un peso bruto mayor que tara + capacidad del carro.", "Revisa el ticket: el carro queda con inspección pendiente."],
     lambda con, b: (_hay(con, b, "pesaje", "resultado='sobrepeso'"), "No hay un pesaje con sobrepeso.")),
    (7, "Poner una restricción a un carro", "Restricciones",
     ["Pon un carro en mal orden o con una retención (por ejemplo desde «Retenciones»)."],
     lambda con, b: (_hay(con, b, "retencion", "1=1"), "No hay una retención nueva.")),
    (8, "Inspeccionar un carro", "Inspección",
     ["Registra una inspección marcando al menos un punto con falla."],
     lambda con, b: (_hay(con, b, "inspeccion", "resultado='falla'"), "No hay una inspección con falla.")),
    (9, "Recibir el turno", "Inicio de turno",
     ["En «Documentación», crea un «Reporte de inicio de turno» con referencia POX.", "Revisa, completa quién recibe y emítelo."], _doc("TURNO_INICIO")),
    (10, "Entregar el turno", "Cierre de turno",
     ["Crea un «Reporte de cierre de turno» con referencia POX, completa quién entrega y emítelo."], _doc("TURNO_CIERRE")),
    (11, "Reportar una incidencia", "Incidencias operativas",
     ["Crea un «Reporte de incidencia» (inventa un caso de práctica), descríbelo y emítelo."], _doc("INCIDENCIA")),
]
POR_ID = {e[0]: e for e in EJERCICIOS}

def _ejercicio(ident):
    e = POR_ID.get(ident)
    if not e:
        raise ReglaError("Ese ejercicio no existe.", 404)
    return e

EJ = [C("id", "Ejercicio", "entero", True, valor="oculto")]

@accion("simulacion", "empezar", "Empezar ejercicio", "ver", EJ, "Desde este momento se revisa lo que hagas en la base de práctica.", oculta=True)
def empezar(con, u, d):
    exigir_practica(con)
    n, titulo, _, pasos, _ = _ejercicio(d["id"])
    base = {t: con.execute(f"SELECT COALESCE(MAX(id),0) FROM {t}").fetchone()[0] for t in TABLAS}
    con.execute("INSERT OR REPLACE INTO sim_ejercicio(id, iniciado_en, base, completado_en, intentos, detalle) VALUES (?,?,?,NULL,0,NULL)",
                (n, ahora(), json.dumps(base)))
    return {"mensaje": f"Ejercicio {n} · {titulo}: " + " ".join(f"{i}) {p}" for i, p in enumerate(pasos, 1)) + " Al terminar, presiona «Comprobar»."}

@accion("simulacion", "comprobar", "Comprobar ejercicio", "ver", EJ, "Revisa si ya quedó hecho.", oculta=True)
def comprobar(con, u, d):
    exigir_practica(con)
    n, titulo, _, _, regla = _ejercicio(d["id"])
    r = con.execute("SELECT * FROM sim_ejercicio WHERE id=?", (n,)).fetchone()
    if not r:
        raise ReglaError("Primero presiona «Empezar» en este ejercicio.")
    ok, falta = regla(con, json.loads(r["base"]))
    con.execute("UPDATE sim_ejercicio SET intentos=intentos+1, completado_en=COALESCE(completado_en, ?), detalle=? WHERE id=?",
                (ahora() if ok else None, None if ok else falta, n))
    return {"mensaje": f"✔ Ejercicio {n} completado: {titulo}." if ok else f"Aún no: {falta}"}

@vista("simulacion", "ejercicios", "Ejercicios de práctica",
       fila=[("simulacion.empezar", "Empezar"), ("simulacion.comprobar", "Comprobar", {"Estado": "En curso"})],
       nota="Todo lo que haces aquí queda en tu base de práctica, con datos ficticios. Nada llega a la operación real.")
def ejercicios(con, f):
    if not es_practica(con):
        return {"filas": [{"Aviso": "Estás en la operación real. Presiona «🎓 Practicar» arriba para entrar al modo práctica y ver los ejercicios."}],
                "resumen": [("Modo", "Operación real")]}
    estado = {r["id"]: r for r in con.execute("SELECT * FROM sim_ejercicio")}
    out = []
    for n, titulo, tema, pasos, _ in EJERCICIOS:
        r = estado.get(n)
        out.append({"_id": n, "#": n, "Ejercicio": titulo, "Practica": tema,
                    "Estado": "Completado" if r and r["completado_en"] else "En curso" if r else "Pendiente",
                    "Qué hacer": " ".join(f"{i}) {p}" for i, p in enumerate(pasos, 1)),
                    "Intentos": r["intentos"] if r else 0, "Observación": (r["detalle"] or "") if r else ""})
    hechos = sum(x["Estado"] == "Completado" for x in out)
    return {"filas": out, "resumen": [("Ejercicios", len(out)), ("Completados", hechos), ("Avance", f"{round(100 * hechos / len(out))} %")]}
