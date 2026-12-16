"""Usuarios y bitácora de auditoría."""
from .nucleo import C, ROLES, ReglaError, accion, actualizar, cadena_integra, filas, si, una, vista
from .db import crear_usuario, hash_clave
from .sesiones import cerrar_de
import secrets, time
from datetime import datetime

ROL = C("rol", "Puesto", req=True, opciones=list(ROLES.items()))
ID = [C("id", "Registro", "entero", True, valor="oculto")]

def validar_clave(clave):
    if len(clave) < 10 or clave.isalpha() or clave.isdigit():
        raise ReglaError("La contraseña necesita al menos 10 caracteres y combinar letras con números o signos.", 400)

@vista("seguridad", "usuarios", "Usuarios", permiso="seguridad",
       fila=[("seguridad.editar", "Cambiar puesto"), ("seguridad.restablecer", "Nueva contraseña"), ("seguridad.activar", "Activar / desactivar"),
             ("seguridad.cerrar_sesiones", "Cerrar sesiones"), ("seguridad.quitar_mfa", "Quitar segundo factor", {"Segundo factor": "Sí"})])
def usuarios(con, f):
    return [{"_id": r["id"], "_valores": {"rol": r["rol"]}, "Usuario": r["nombre"], "Puesto": ROLES.get(r["rol"], r["rol"]), "Activo": si(r["activo"]),
             "Segundo factor": si(r["mfa_secreto"]), "Sesiones abiertas": r["n"]}
            for r in con.execute("""SELECT u.*, (SELECT COUNT(*) FROM sesion s WHERE s.usuario=u.nombre AND s.expira>?) n
                                    FROM usuario u ORDER BY nombre""", (time.time(),))]

def _hora(x):
    return datetime.fromtimestamp(x).strftime("%Y-%m-%d %H:%M") if x else ""

@vista("seguridad", "sesiones", "Sesiones abiertas", permiso="seguridad",
       nota="Cada sesión dura 8 horas y sigue abierta aunque se reinicie el programa. Horas de este equipo.")
def sesiones_abiertas(con, f):
    rs = con.execute("SELECT * FROM sesion WHERE expira>? ORDER BY ultimo_uso DESC", (time.time(),)).fetchall()
    return {"filas": [{"Usuario": r["usuario"], "Inició": _hora(r["creada"]), "Último uso": _hora(r["ultimo_uso"]), "Vence": _hora(r["expira"]),
                       "Desde": "otro equipo de la red" if r["remoto"] else "este equipo", "Práctica": si(r["practica"])} for r in rs],
            "resumen": [("Sesiones abiertas", len(rs)), ("Personas", len({r["usuario"] for r in rs})),
                        ("Desde otros equipos", sum(1 for r in rs if r["remoto"]))]}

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
    n = cerrar_de(con, r["nombre"])          # quien tuviera la contraseña anterior queda fuera
    return {"mensaje": f"Contraseña cambiada para {r['nombre']}." + (f" Se cerraron {n} sesión(es) abiertas." if n else "")}

@accion("seguridad", "activar", "Activar o desactivar usuario", "seguridad", ID, oculta=True)
def activar(con, u, d):
    r = una(con, "SELECT * FROM usuario WHERE id=?", d["id"], error="Usuario inexistente.")
    if r["nombre"] == u["nombre"]:
        raise ReglaError("No puedes desactivarte a ti mismo.")
    actualizar(con, "usuario", r["id"], {"activo": 0 if r["activo"] else 1})
    if r["activo"]:
        cerrar_de(con, r["nombre"])

@accion("seguridad", "cerrar_sesiones", "Cerrar sesiones", "seguridad", ID,
        "La persona tendrá que volver a entrar en todos sus equipos.", oculta=True)
def cerrar_sesiones(con, u, d):
    r = una(con, "SELECT * FROM usuario WHERE id=?", d["id"], error="Usuario inexistente.")
    if r["nombre"] == u["nombre"]:
        raise ReglaError("Para tus propias sesiones usa «Acceso → Cerrar mis otras sesiones».")
    n = cerrar_de(con, r["nombre"])
    return {"mensaje": f"Se cerraron {n} sesión(es) de {r['nombre']}."}

@accion("seguridad", "quitar_mfa", "Quitar segundo factor", "seguridad", ID + [C("motivo", "Motivo (p. ej. perdió el teléfono)", req=True)],
        "Úsalo solo después de confirmar en persona quién lo pide. La persona entrará solo con contraseña hasta que lo active de nuevo.",
        oculta=True)
def quitar_mfa(con, u, d):
    r = una(con, "SELECT * FROM usuario WHERE id=?", d["id"], error="Usuario inexistente.")
    if not r["mfa_secreto"]:
        raise ReglaError("Esa persona no tiene segundo factor.")
    actualizar(con, "usuario", r["id"], {"mfa_secreto": None, "mfa_pendiente": None, "mfa_ultimo": None, "mfa_respaldo": None})
    cerrar_de(con, r["nombre"])
    return {"mensaje": f"Se quitó el segundo factor de {r['nombre']} y se cerraron sus sesiones."}

@accion("seguridad", "mi_clave", "Cambiar mi contraseña", "ver",
        [C("clave_actual", "Contraseña actual", "clave", True), C("clave", "Contraseña nueva", "clave", True)], oculta=True)
def mi_clave(con, u, d):
    r = una(con, "SELECT * FROM usuario WHERE nombre=?", u["nombre"])
    if not secrets.compare_digest(hash_clave(d["clave_actual"], r["sal"]), r["hash"]):
        raise ReglaError("La contraseña actual no coincide.", 400)
    validar_clave(d["clave"])
    sal = secrets.token_bytes(16)
    actualizar(con, "usuario", r["id"], {"sal": sal, "hash": hash_clave(d["clave"], sal)})
