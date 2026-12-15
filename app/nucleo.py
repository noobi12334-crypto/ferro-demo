"""Núcleo: permisos, transacciones, bitácora y registro de vistas y acciones.

Cada módulo declara sus vistas (tablas y reportes) y sus acciones (formularios). La interfaz
se construye a partir de esas declaraciones, y toda acción queda en la bitácora.
"""
import hashlib, json
from contextlib import contextmanager
from datetime import datetime, timezone

class ReglaError(Exception):
    def __init__(self, mensaje, codigo=409):
        super().__init__(mensaje)
        self.codigo = codigo

ROLES = {"consulta": "Consulta", "mesa_carros": "Mesa de Carros", "jefe_patio": "Jefe de Patio",
         "edi": "Operador EDI", "rampa": "Rampa intermodal", "comercial": "Comercial", "admin": "Administrador"}
_T = set(ROLES)
PERMISOS = {
    "ver": _T,
    "mover": {"mesa_carros", "jefe_patio", "admin"},
    "confirmar": {"jefe_patio", "admin"},
    "guias": {"mesa_carros", "comercial", "admin"},
    "edi": {"edi", "admin"},
    "intermodal": {"rampa", "jefe_patio", "admin"},
    "comercial": {"comercial", "admin"},
    "liberar": {"jefe_patio", "mesa_carros", "comercial", "admin"},
    "automatizar": {"jefe_patio", "admin"},
    "bascula": {"mesa_carros", "jefe_patio", "admin"},
    "mantenimiento": {"jefe_patio", "admin"},
    "documentos": {"mesa_carros", "jefe_patio", "comercial", "edi", "admin"},
    "incidencias": {"mesa_carros", "jefe_patio", "rampa", "comercial", "edi", "admin"},
    "capacitacion": {"mesa_carros", "jefe_patio", "edi", "rampa", "comercial", "admin"},
    "maestros": {"admin"},
    "utilerias": {"admin"},
    "seguridad": {"admin"},
    "personal": {"jefe_patio", "admin"},        # datos de personas: solo supervisión
}

def puede(usuario, permiso):
    return usuario["rol"] in PERMISOS[permiso]

def exigir(usuario, permiso):
    if not puede(usuario, permiso):
        raise ReglaError(f"Tu puesto ({ROLES.get(usuario['rol'], usuario['rol'])}) no tiene permiso para esta operación.", 403)

def ahora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

@contextmanager
def transaccion(con):
    if con.in_transaction:        # acciones que llaman a otras comparten transacción
        yield
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise

def registrar(con, usuario, accion, detalle):
    """Bitácora encadenada: alterar un registro anterior rompe la cadena."""
    ult = con.execute("SELECT hash FROM bitacora ORDER BY id DESC LIMIT 1").fetchone()
    previo = ult["hash"] if ult else "0" * 64
    fecha, texto = ahora(), json.dumps(detalle, ensure_ascii=False, sort_keys=True, default=str)
    h = hashlib.sha256(json.dumps([previo, fecha, usuario, accion, texto]).encode()).hexdigest()
    con.execute("INSERT INTO bitacora(fecha,usuario,accion,detalle,hash_previo,hash) VALUES(?,?,?,?,?,?)",
                (fecha, usuario, accion, texto, previo, h))

def cadena_integra(con):
    previo = "0" * 64
    for r in con.execute("SELECT * FROM bitacora ORDER BY id"):
        h = hashlib.sha256(json.dumps([previo, r["fecha"], r["usuario"], r["accion"], r["detalle"]]).encode()).hexdigest()
        if r["hash_previo"] != previo or r["hash"] != h:
            return False
        previo = r["hash"]
    return True

# ---------------------------------------------------------------- consultas
def filas(con, sql, *args):
    return [dict(r) for r in con.execute(sql, args)]

def una(con, sql, *args, error=None):
    r = con.execute(sql, args).fetchone()
    if r is None and error:
        raise ReglaError(error, 404)
    return r

def insertar(con, tabla, datos):
    cols = ",".join(datos)
    return con.execute(f"INSERT INTO {tabla}({cols}) VALUES({','.join('?' * len(datos))})", list(datos.values())).lastrowid

def actualizar(con, tabla, ident, datos):
    if datos:
        con.execute(f"UPDATE {tabla} SET {','.join(k + '=?' for k in datos)} WHERE id=?", [*datos.values(), ident])

# ---------------------------------------------------------------- registro de interfaz
MODULOS = [("pizarra", "Pizarras operativas"), ("red", "Mapa de la red"), ("patio", "Patio y Mesa de Carros"),
           ("trenes", "Camino e intercambios"), ("basculas", "Básculas e inspección"), ("mantenimiento", "Mantenimiento y locomotoras"),
           ("documentos", "Documentación ferroviaria"), ("logistica", "Logística y planeación"),
           ("personal", "Control de personal"), ("guias", "Guías y eBOL"), ("pedidos", "Pedidos de carros"),
           ("retenciones", "Retenciones"), ("intermodal", "Intermodal"), ("edi", "Centro EDI"),
           ("automatizacion", "Automatización"), ("cobros", "Demoras y cargos"), ("tarifas", "Tarifas"),
           ("reportes", "Reportes y estadísticas"), ("capacitacion", "Autocapacitación"),
           ("conocimiento", "FerroIA y conocimiento"), ("simulacion", "Simulador ferroviario"),
           ("catalogos", "Catálogos"), ("utilerias", "Utilerías"), ("seguridad", "Seguridad y bitácora")]
VISTAS, ACCIONES = {}, {}

def C(nombre, titulo, tipo="texto", req=False, opciones=None, valor=None):
    return {"nombre": nombre, "titulo": titulo, "tipo": tipo, "req": req, "opciones": opciones, "valor": valor}

def vista(modulo, ident, titulo, permiso="ver", filtros=(), fila=(), nota=""):
    """fila: botones por renglón -> (id_accion, texto, {columna: valor requerido})."""
    def deco(fn):
        VISTAS[f"{modulo}.{ident}"] = {"modulo": modulo, "titulo": titulo, "permiso": permiso, "filtros": list(filtros),
                                       "fila": [list(f) + [None] * (3 - len(f)) for f in fila], "nota": nota, "fn": fn}
        return fn
    return deco

def accion(modulo, ident, titulo, permiso, campos=(), nota="", oculta=False, transaccion=True):
    """transaccion=False: la función maneja la base por su cuenta (p. ej. respaldos); la bitácora se anota después."""
    def deco(fn):
        ACCIONES[f"{modulo}.{ident}"] = {"modulo": modulo, "titulo": titulo, "permiso": permiso, "campos": list(campos),
                                         "nota": nota, "oculta": oculta, "transaccion": transaccion, "fn": fn}
        return fn
    return deco

def limpiar(campos, datos):
    """Valida y convierte los datos de un formulario según sus campos declarados."""
    out = {}
    for c in campos:
        v = datos.get(c["nombre"])
        if isinstance(v, str):
            v = v.strip()
        if c["tipo"] == "casilla":
            out[c["nombre"]] = 1 if str(v).lower() in ("1", "on", "true", "si", "sí", "x") else 0
            continue
        if v is None or v == "":
            if c["req"]:
                raise ReglaError(f"Falta: {c['titulo']}.", 400)
            out[c["nombre"]] = None
            continue
        try:
            if c["tipo"] == "entero":
                v = int(v)
            elif c["tipo"] == "numero":
                v = float(v)
                if v != v or v in (float("inf"), float("-inf")):
                    raise ValueError
            else:
                v = str(v)
                if len(v) > {"area": 500_000, "foto": 1_400_000}.get(c["tipo"], 300):
                    raise ReglaError(f"Demasiado largo: {c['titulo']}.", 400)
        except (ValueError, TypeError):
            raise ReglaError(f"Valor no válido en: {c['titulo']}.", 400)
        if c["tipo"] == "fecha":
            try:
                datetime.strptime(v, "%Y-%m-%d")
            except ValueError:
                raise ReglaError(f"Fecha no válida en: {c['titulo']}.", 400)
        if c["tipo"] == "fechahora":
            try:
                datetime.strptime(v, "%Y-%m-%dT%H:%M")
            except ValueError:
                raise ReglaError(f"Fecha y hora no válidas en: {c['titulo']}.", 400)
        if c["tipo"] in ("entero", "numero") and v < 0:
            raise ReglaError(f"No puede ser negativo: {c['titulo']}.", 400)
        if isinstance(c["opciones"], list) and str(v) not in [str(o[0]) for o in c["opciones"]]:
            raise ReglaError(f"Opción no válida en: {c['titulo']}.", 400)
        out[c["nombre"]] = v
    return out

def ejecutar(con, usuario, clave, datos):
    a = ACCIONES.get(clave)
    if not a:
        raise ReglaError("Operación desconocida.", 404)
    exigir(usuario, a["permiso"])
    d = limpiar(a["campos"], datos)
    seguro = {k: v for k, v in d.items() if v not in (None, "") and "clave" not in k and k != "mensaje"}
    if not a["transaccion"]:
        r = a["fn"](con, usuario, d) or {}
        with transaccion(con):
            registrar(con, usuario["nombre"], clave, seguro)
        r.setdefault("mensaje", "Operación registrada.")
        return r
    with transaccion(con):
        r = a["fn"](con, usuario, d) or {}
        registrar(con, usuario["nombre"], clave, seguro)
    r.setdefault("mensaje", "Operación registrada.")
    return r

# ---------------------------------------------------------------- listas para formularios
FUENTES = {}

def fuente(nombre):
    def deco(fn):
        FUENTES[nombre] = fn
        return fn
    return deco

def si(v):
    return "Sí" if v else "No"

def hoy():
    return ahora()[:10]

def parametro(con, clave):
    r = con.execute("SELECT valor FROM parametro WHERE clave=?", (clave,)).fetchone()
    return r["valor"] if r else ""

def anotar_borrado(con, usuario, que, motivo, datos):
    insertar(con, "borrado", {"fecha": ahora(), "usuario": usuario["nombre"], "que": que, "motivo": motivo,
                              "datos": json.dumps(datos, ensure_ascii=False, default=str)})
