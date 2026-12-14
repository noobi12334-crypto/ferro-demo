"""Control de personal: catálogo, habilitaciones, descansos y asignación de tripulaciones.

Alcance según el programa institucional: «Catálogo y asignación de tripulaciones; registro de habilitación y descanso».
No calcula jornadas legales ni descansos mínimos: registra lo que captura el personal autorizado.
Solo se guardan datos de trabajo; no se capturan datos de salud ni diagnósticos.
"""
from datetime import datetime, timedelta

from .nucleo import (C, ReglaError, accion, actualizar, ahora, anotar_borrado, filas, fuente, insertar, si, una, vista)

DIAS_AVISO = 30          # una habilitación se marca «por vencer» con esta anticipación
ACTIVOS = ("en_formación", "anticipado")
ID = [C("id", "Registro", "entero", True, valor="oculto")]

def _hoy_local():
    return datetime.now().strftime("%Y-%m-%d")

def _ahora_local():
    return datetime.now().strftime("%Y-%m-%dT%H:%M")

def _bonita(fecha_hora):
    return fecha_hora.replace("T", " ")

def habilitacion_de(con, pid):
    """(estado, vence) según la habilitación que vence más tarde."""
    r = con.execute("SELECT MAX(vence) v FROM habilitacion WHERE persona_id=?", (pid,)).fetchone()
    if not r["v"]:
        return "Sin registro", ""
    if r["v"] < _hoy_local():
        return "Vencida", r["v"]
    limite = (datetime.now() + timedelta(days=DIAS_AVISO)).strftime("%Y-%m-%d")
    return ("Por vencer" if r["v"] <= limite else "Vigente"), r["v"]

def descanso_actual(con, pid):
    n = _ahora_local()
    return con.execute("""SELECT * FROM descanso WHERE persona_id=? AND anulado_motivo IS NULL AND desde<=? AND hasta>?
                          ORDER BY hasta DESC""", (pid, n, n)).fetchone()

def tren_actual(con, pid):
    return con.execute("""SELECT t.* FROM tripulacion x JOIN tren t ON t.id=x.tren_id
        WHERE x.persona_id=? AND x.retirada_en IS NULL AND t.estado IN (?,?)""", (pid, *ACTIVOS)).fetchone()

def situacion(con, p):
    if not p["activo"]:
        return "Baja"
    if tren_actual(con, p["id"]):
        return "Asignada a tren"
    if descanso_actual(con, p["id"]):
        return "En descanso"
    if habilitacion_de(con, p["id"])[0] in ("Vencida", "Sin registro"):
        return "Sin habilitación vigente"
    return "Disponible"

# ---------------------------------------------------------------- listas
@fuente("personas")
def _personas(con):
    return [(r["id"], f"{r['numero']} · {r['nombre']} · {r['puesto']}") for r in
            con.execute("SELECT * FROM persona WHERE activo=1 ORDER BY nombre")]

@fuente("trenes_tripulables")
def _trenes(con):
    return [(r["id"], f"#{r['id']} {r['identificacion']} ({r['estado'].replace('_', ' ')})") for r in
            con.execute("SELECT * FROM tren WHERE estado IN (?,?) ORDER BY id DESC", ACTIVOS)]

# ---------------------------------------------------------------- vistas
@vista("personal", "personal", "Personal", permiso="personal",
       fila=[("personal.editar", "Editar"), ("personal.habilitar", "Habilitación", {"Activo": "Sí"}),
             ("personal.descanso", "Descanso", {"Activo": "Sí"}), ("personal.baja", "Dar de baja", {"Activo": "Sí"}),
             ("personal.reactivar", "Reactivar", {"Activo": "No"})])
def personal(con, f):
    out = []
    for p in con.execute("SELECT * FROM persona ORDER BY activo DESC, nombre"):
        estado, vence = habilitacion_de(con, p["id"])
        d, t = descanso_actual(con, p["id"]), tren_actual(con, p["id"])
        out.append({"_id": p["id"], "_valores": {"persona_id": p["id"], "numero": p["numero"], "nombre": p["nombre"], "puesto": p["puesto"]},
                    "No.": p["numero"], "Nombre": p["nombre"], "Puesto": p["puesto"], "Situación": situacion(con, p),
                    "Habilitación": estado + (f" ({vence})" if vence else ""),
                    "Descansa hasta": _bonita(d["hasta"]) if d else "", "Tren": f"#{t['id']} {t['identificacion']}" if t else "",
                    "Activo": si(p["activo"])})
    cuenta = lambda s: sum(r["Situación"] == s for r in out)
    return {"filas": out, "resumen": [("Disponibles", cuenta("Disponible")), ("Asignadas a tren", cuenta("Asignada a tren")),
            ("En descanso", cuenta("En descanso")), ("Sin habilitación vigente", cuenta("Sin habilitación vigente"))]}

@vista("personal", "tripulaciones", "Tripulaciones", permiso="personal",
       fila=[("personal.quitar", "Quitar", {"Asignación": "vigente"})])
def tripulaciones(con, f):
    out = []
    for r in con.execute("""SELECT x.*, t.identificacion, t.estado, p.numero, p.nombre FROM tripulacion x
            JOIN tren t ON t.id=x.tren_id JOIN persona p ON p.id=x.persona_id ORDER BY x.id DESC LIMIT 500"""):
        vigente = not r["retirada_en"] and r["estado"] in ACTIVOS
        out.append({"_id": r["id"], "Tren": f"#{r['tren_id']} {r['identificacion']}", "Estado del tren": r["estado"].replace("_", " "),
                    "No.": r["numero"], "Nombre": r["nombre"], "Función": r["funcion"], "Asignó": r["asignada_por"],
                    "Asignación": "vigente" if vigente else ("retirada" if r["retirada_en"] else "terminada")})
    return out

@vista("personal", "habilitaciones", "Habilitaciones", permiso="personal", fila=[("personal.anular_habilitacion", "Anular")])
def habilitaciones(con, f):
    limite = (datetime.now() + timedelta(days=DIAS_AVISO)).strftime("%Y-%m-%d")
    out = [{"_id": r["id"], "No.": r["numero"], "Nombre": r["persona"], "Habilitación": r["nombre"], "Vence": r["vence"],
            "Estado": "Vencida" if r["vence"] < _hoy_local() else "Por vencer" if r["vence"] <= limite else "Vigente"}
           for r in con.execute("""SELECT h.*, p.numero, p.nombre persona FROM habilitacion h JOIN persona p ON p.id=h.persona_id
                                   WHERE p.activo=1 ORDER BY h.vence""")]
    return {"filas": out, "resumen": [("Vencidas", sum(r["Estado"] == "Vencida" for r in out)),
                                      ("Por vencer", sum(r["Estado"] == "Por vencer" for r in out))]}

@vista("personal", "descansos", "Descansos", permiso="personal", fila=[("personal.anular_descanso", "Anular", {"Estado": "en curso"}),
                                                                       ("personal.anular_descanso", "Anular", {"Estado": "programado"})])
def descansos(con, f):
    n = _ahora_local()
    return [{"_id": r["id"], "No.": r["numero"], "Nombre": r["nombre"], "Desde": _bonita(r["desde"]), "Hasta": _bonita(r["hasta"]),
             "Estado": "anulado" if r["anulado_motivo"] else "programado" if r["desde"] > n else "en curso" if r["hasta"] > n else "terminado",
             "Registró": r["registrado_por"]}
            for r in con.execute("""SELECT d.*, p.numero, p.nombre FROM descanso d JOIN persona p ON p.id=d.persona_id
                                    ORDER BY d.desde DESC LIMIT 500""")]

# ---------------------------------------------------------------- acciones
CAMPOS_PERSONA = [C("numero", "Número de empleado", req=True), C("nombre", "Nombre completo", req=True), C("puesto", "Puesto", req=True)]

def _persona(con, pid, activa=True):
    p = una(con, "SELECT * FROM persona WHERE id=?", pid, error="Persona inexistente.")
    if activa and not p["activo"]:
        raise ReglaError("Esa persona está dada de baja.")
    return p

def _numero_libre(con, numero, propio=0):
    if con.execute("SELECT 1 FROM persona WHERE numero=? AND id<>?", (numero, propio)).fetchone():
        raise ReglaError("Ya hay una persona con ese número de empleado.")

@accion("personal", "alta", "Dar de alta a una persona", "personal", CAMPOS_PERSONA,
        "Captura solo datos de trabajo.")
def alta(con, u, d):
    _numero_libre(con, d["numero"])
    insertar(con, "persona", d)
    return {"mensaje": f"{d['nombre']} quedó en el catálogo. Falta registrar su habilitación."}

@accion("personal", "editar", "Editar persona", "personal", ID + CAMPOS_PERSONA, oculta=True)
def editar(con, u, d):
    p = _persona(con, d.pop("id"), activa=False)
    _numero_libre(con, d["numero"], p["id"])
    actualizar(con, "persona", p["id"], d)

@accion("personal", "baja", "Dar de baja", "personal", ID + [C("motivo", "Motivo", req=True)],
        "No borra su historial.", oculta=True)
def baja(con, u, d):
    p = _persona(con, d["id"])
    if tren_actual(con, p["id"]):
        raise ReglaError("Está asignada a un tren. Primero quítala de la tripulación.")
    actualizar(con, "persona", p["id"], {"activo": 0})

@accion("personal", "reactivar", "Reactivar persona", "personal", ID, oculta=True)
def reactivar(con, u, d):
    actualizar(con, "persona", _persona(con, d["id"], activa=False)["id"], {"activo": 1})

@accion("personal", "habilitar", "Registrar habilitación", "personal",
        [C("persona_id", "Persona", "entero", True, "personas"), C("nombre", "Habilitación", req=True), C("vence", "Vence", "fecha", True)])
def habilitar(con, u, d):
    _persona(con, d["persona_id"])
    insertar(con, "habilitacion", {**d, "registrada_por": u["nombre"], "registrada_en": ahora()})
    if d["vence"] < _hoy_local():
        return {"mensaje": "Registrada, pero ya está vencida: no permite asignar a esa persona."}

@accion("personal", "anular_habilitacion", "Anular habilitación", "personal", ID + [C("motivo", "Motivo", req=True)], oculta=True)
def anular_habilitacion(con, u, d):
    h = una(con, "SELECT * FROM habilitacion WHERE id=?", d["id"], error="Habilitación inexistente.")
    anotar_borrado(con, u, "habilitación " + h["nombre"], d["motivo"], dict(h))
    con.execute("DELETE FROM habilitacion WHERE id=?", (h["id"],))

@accion("personal", "descanso", "Registrar descanso", "personal",
        [C("persona_id", "Persona", "entero", True, "personas"), C("desde", "Empieza", "fechahora", True),
         C("hasta", "Termina", "fechahora", True)])
def descanso(con, u, d):
    p = _persona(con, d["persona_id"])
    if d["hasta"] <= d["desde"]:
        raise ReglaError("El descanso debe terminar después de empezar.", 400)
    insertar(con, "descanso", {**d, "registrado_por": u["nombre"]})
    if tren_actual(con, p["id"]) and d["desde"] <= _ahora_local() < d["hasta"]:
        return {"mensaje": "Descanso registrado. Atención: la persona sigue asignada a un tren; revisa la tripulación."}

@accion("personal", "anular_descanso", "Anular descanso", "personal", ID + [C("motivo", "Motivo", req=True)],
        "Úsalo para corregir una captura equivocada. Queda registrado.", oculta=True)
def anular_descanso(con, u, d):
    r = una(con, "SELECT * FROM descanso WHERE id=?", d["id"], error="Descanso inexistente.")
    if r["anulado_motivo"]:
        raise ReglaError("Ese descanso ya estaba anulado.")
    actualizar(con, "descanso", r["id"], {"anulado_motivo": d["motivo"]})

@accion("personal", "asignar", "Asignar tripulación a un tren", "personal",
        [C("tren_id", "Tren", "entero", True, "trenes_tripulables"), C("persona_id", "Persona", "entero", True, "personas"),
         C("funcion", "Función en el tren", req=True)],
        "Registra la asignación. No autoriza la circulación: eso corresponde a despacho.")
def asignar(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["tren_id"], error="Tren inexistente.")
    if t["estado"] not in ACTIVOS:
        raise ReglaError("Solo se asigna tripulación a trenes en formación o anticipados.")
    p = _persona(con, d["persona_id"])
    if habilitacion_de(con, p["id"])[0] in ("Vencida", "Sin registro"):
        raise ReglaError(f"No se puede asignar: {p['nombre']} no tiene una habilitación vigente.")
    r = descanso_actual(con, p["id"])
    if r:
        raise ReglaError(f"No se puede asignar: {p['nombre']} está en descanso hasta {_bonita(r['hasta'])}.")
    otro = tren_actual(con, p["id"])
    if otro:
        raise ReglaError(f"{p['nombre']} ya está asignada al tren #{otro['id']} {otro['identificacion']}.")
    insertar(con, "tripulacion", {**d, "asignada_por": u["nombre"], "asignada_en": ahora()})
    aviso = " Su habilitación está por vencer." if habilitacion_de(con, p["id"])[0] == "Por vencer" else ""
    return {"mensaje": f"{p['nombre']} asignada al tren {t['identificacion']}.{aviso}"}

@accion("personal", "quitar", "Quitar de la tripulación", "personal", ID + [C("motivo", "Motivo", req=True)], oculta=True)
def quitar(con, u, d):
    r = una(con, "SELECT * FROM tripulacion WHERE id=?", d["id"], error="Asignación inexistente.")
    if r["retirada_en"]:
        raise ReglaError("Ya se había quitado.")
    actualizar(con, "tripulacion", r["id"], {"retirada_en": ahora(), "retirada_motivo": d["motivo"]})
