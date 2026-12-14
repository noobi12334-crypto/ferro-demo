"""Usuarios y bitácora de auditoría."""
from .nucleo import C, ROLES, ReglaError, accion, actualizar, cadena_integra, filas, si, una, vista
from .db import crear_usuario, hash_clave
import secrets

ROL = C("rol", "Puesto", req=True, opciones=list(ROLES.items()))
ID = [C("id", "Registro", "entero", True, valor="oculto")]

def validar_clave(clave):
    if len(clave) < 10 or clave.isalpha() or clave.isdigit():
        raise ReglaError("La contraseña necesita al menos 10 caracteres y combinar letras con números o signos.", 400)

@vista("seguridad", "usuarios", "Usuarios", permiso="seguridad",
       fila=[("seguridad.editar", "Cambiar puesto"), ("seguridad.restablecer", "Nueva contraseña"), ("seguridad.activar", "Activar / desactivar")])
def usuarios(con, f):
    return [{"_id": r["id"], "_valores": {"rol": r["rol"]}, "Usuario": r["nombre"], "Puesto": ROLES.get(r["rol"], r["rol"]), "Activo": si(r["activo"])}
            for r in con.execute("SELECT * FROM usuario ORDER BY nombre")]

@vista("seguridad", "bitacora", "Bitácora de auditoría", permiso="seguridad", filtros=[C("usuario", "Usuario")])
def bitacora(con, f):
    sql, args = "SELECT * FROM bitacora", []
    if f.get("usuario"):
        sql += " WHERE usuario=?"; args.append(f["usuario"])
    return {"filas": [{"#": r["id"], "Fecha (UTC)": r["fecha"][:19].replace("T", " "), "Usuario": r["usuario"], "Acción": r["accion"], "Detalle": r["detalle"][:300]}
                      for r in con.execute(sql + " ORDER BY id DESC LIMIT 500", args)],
            "resumen": [("Cadena de auditoría", "íntegra" if cadena_integra(con) else "ALTERADA")]}

@accion("seguridad", "nuevo", "Nuevo usuario", "seguridad", [C("nombre", "Usuario", req=True), ROL, C("clave", "Contraseña inicial", "clave", True)])
def nuevo(con, u, d):
    validar_clave(d["clave"])
    if con.execute("SELECT 1 FROM usuario WHERE nombre=?", (d["nombre"].lower(),)).fetchone():
        raise ReglaError("Ese usuario ya existe.")
    crear_usuario(con, d["nombre"].lower(), d["rol"], d["clave"])

@accion("seguridad", "editar", "Cambiar puesto", "seguridad", ID + [ROL], oculta=True)
def editar(con, u, d):
    r = una(con, "SELECT * FROM usuario WHERE id=?", d["id"], error="Usuario inexistente.")
    if r["nombre"] == u["nombre"]:
        raise ReglaError("No puedes cambiar tu propio puesto.")
    actualizar(con, "usuario", r["id"], {"rol": d["rol"]})

@accion("seguridad", "restablecer", "Nueva contraseña", "seguridad", ID + [C("clave", "Contraseña nueva", "clave", True)], oculta=True)
def restablecer(con, u, d):
    r = una(con, "SELECT * FROM usuario WHERE id=?", d["id"], error="Usuario inexistente.")
    validar_clave(d["clave"])
    sal = secrets.token_bytes(16)
    actualizar(con, "usuario", r["id"], {"sal": sal, "hash": hash_clave(d["clave"], sal)})

@accion("seguridad", "activar", "Activar o desactivar usuario", "seguridad", ID, oculta=True)
def activar(con, u, d):
    r = una(con, "SELECT * FROM usuario WHERE id=?", d["id"], error="Usuario inexistente.")
    if r["nombre"] == u["nombre"]:
        raise ReglaError("No puedes desactivarte a ti mismo.")
    actualizar(con, "usuario", r["id"], {"activo": 0 if r["activo"] else 1})

@accion("seguridad", "mi_clave", "Cambiar mi contraseña", "ver",
        [C("clave_actual", "Contraseña actual", "clave", True), C("clave", "Contraseña nueva", "clave", True)], oculta=True)
def mi_clave(con, u, d):
    r = una(con, "SELECT * FROM usuario WHERE nombre=?", u["nombre"])
    if not secrets.compare_digest(hash_clave(d["clave_actual"], r["sal"]), r["hash"]):
        raise ReglaError("La contraseña actual no coincide.", 400)
    validar_clave(d["clave"])
    sal = secrets.token_bytes(16)
    actualizar(con, "usuario", r["id"], {"sal": sal, "hash": hash_clave(d["clave"], sal)})
