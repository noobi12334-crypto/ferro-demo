"""Servidor local: API y archivos de la interfaz. Usa solo la biblioteca estándar de Python."""
import csv, io, ipaddress, json, logging, os, secrets, sqlite3, ssl, sys, threading, time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import VERSION, db, nucleo
from . import patio, comercial, intermodal, edi, reglas, catalogos, utilerias, seguridad, reportes, personal   # registran vistas y acciones
from . import asistente, alertas, respaldos, red, historial, toneladas, inspeccion, basculas, documentos, simulacion, locomotoras, pizarras, tablero, equipo, recorrido, modelos_carro
from . import ia                    # después de los módulos: lee sus vistas y acciones
from . import sesiones as ses, certificado
from .nucleo import ReglaError, ACCIONES, VISTAS, FUENTES, MODULOS, puede, exigir

WEB = Path(__file__).resolve().parent.parent / "web"
ESTATICOS = {"/": ("index.html", "text/html"), "/index.html": ("index.html", "text/html"),
             "/app.js": ("app.js", "text/javascript"), "/ayuda.js": ("ayuda.js", "text/javascript"), "/opciones.js": ("opciones.js", "text/javascript"), "/arrastre.js": ("arrastre.js", "text/javascript"), "/drawer.js": ("drawer.js", "text/javascript"), "/documentos.js": ("documentos.js", "text/javascript"), "/edi.js": ("edi.js", "text/javascript"), "/simulacion.js": ("simulacion.js", "text/javascript"), "/seguridad.js": ("seguridad.js", "text/javascript"), "/tablero.js": ("tablero.js", "text/javascript"), "/carros.js": ("carros.js", "text/javascript"),
             "/pizarra.html": ("pizarra.html", "text/html"), "/pizarra.js": ("pizarra.js", "text/javascript"), "/pizarra.css": ("pizarra.css", "text/css"), "/estilos.css": ("estilos.css", "text/css"),
             "/marca.css": ("marca.css", "text/css"), "/logo.png": ("logo.png", "image/png"),
             "/manifest.json": ("manifest.json", "application/manifest+json"),
             "/icono-192.png": ("icono-192.png", "image/png"), "/icono-512.png": ("icono-512.png", "image/png")}
MAXIMO = 1_500_000

# Versión pública (FERRO_MARCA=neutral): sin el nombre, el logo ni los colores de Tren Maya, para que nadie la tome
# por un sistema oficial. Las terminales de Tren Maya siguen como datos de ejemplo.
NEUTRAL = {
    "index.html": [("<title>Tren Maya · Gestión de carga (prototipo)</title>", "<title>FerroGestión · Gestión de carga (prototipo)</title>"),
                   ("<h1>Tren Maya · Gestión de carga</h1>", "<h1>FerroGestión · Gestión de carga</h1>"),
                   ('alt="">Tren Maya<small', 'alt="">FerroGestión<small'),
                   ("No es un sistema oficial de Tren Maya.",
                    "No es un sistema oficial ni está afiliado a Tren Maya ni a ningún ferrocarril."),
                   ("<li>En la demostración, la contraseña inicial aparece en la ventana de Terminal.</li>",
                    "<li>Pide tu usuario y contraseña a quien administra este sitio.</li>")],
    "manifest.json": [("Tren Maya · Gestión de carga (prototipo)", "FerroGestión · Gestión de carga (prototipo)"),
                      ("Tren Maya carga", "FerroGestión")],
}

def marca_neutral():
    return os.environ.get("FERRO_MARCA", "").lower() == "neutral"

class Respuesta:
    def __init__(self, cuerpo, estado=200, tipo="application/json; charset=utf-8", cabeceras=()):
        if not isinstance(cuerpo, (bytes, str)):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False, default=str)
        self.cuerpo = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
        self.estado, self.tipo, self.cabeceras = estado, tipo, list(cabeceras)

def _campo(con, c):
    op = c["opciones"]
    if isinstance(op, str):
        op = FUENTES[op](con)
    return {**c, "opciones": [list(o) for o in op] if op is not None else None}

class Aplicacion:
    def __init__(self, ruta_db=None, clave_demo=None, clave_admin=None):
        """Con «clave_admin» (versión pública) los usuarios demo nacen con contraseñas al azar que nadie conoce, salvo
        admin, que usa esa clave; nada se imprime. Solo cuenta al crear la base: después se cambia desde la web."""
        self.ruta_db, self.intentos, self.https = ruta_db, {}, False
        self.conversaciones = {}         # token de sesión -> mensajes con la IA (se pierden al cerrar el programa)
        clave = (secrets.token_urlsafe(18) if clave_admin else None) or clave_demo or os.environ.get("FERRO_CLAVE_DEMO") or secrets.token_urlsafe(9)
        self.clave_inicial = clave
        con = db.conectar(ruta_db)
        if db.inicializar(con, clave):
            if clave_admin:
                sal = secrets.token_bytes(16)
                with nucleo.transaccion(con):
                    con.execute("UPDATE usuario SET sal=?, hash=? WHERE nombre='admin'", (sal, db.hash_clave(clave_admin, sal)))
                    if marca_neutral():
                        con.execute("UPDATE ferrocarril SET nombre='Ferrocarril de demostración (prototipo)' WHERE scac='FDEM'")
                print("Base nueva con datos ficticios. Entra como «admin» con la clave de FERRO_CLAVE_ADMIN; "
                      "a los demás usuarios ponles contraseña en Seguridad.", flush=True)
            else:
                print(f"\nUsuarios demo: {', '.join(n for n, _ in db.USUARIOS_DEMO)}\nContraseña inicial: {clave}\n")
        con.close()
        self.sesiones = ses.Sesiones(ruta_db)      # en la base: sobreviven a un reinicio del programa
        self.sesiones.limpiar()

    # ------------------------------------------------------------ rutas
    def entrar(self, con, _u, b, pet):
        nombre = str(b.get("usuario", ""))[:40].lower()
        fallos = [t for t in self.intentos.get(nombre, []) if t > time.time() - 300]
        if len(fallos) >= 5:
            raise ReglaError("Demasiados intentos; espera 5 minutos.", 429)
        r = con.execute("SELECT * FROM usuario WHERE nombre=? AND activo=1", (nombre,)).fetchone()
        if not r or not secrets.compare_digest(db.hash_clave(str(b.get("clave", "")), r["sal"]), r["hash"]):
            self.intentos[nombre] = fallos + [time.time()]
            with nucleo.transaccion(con):
                nucleo.registrar(con, nombre, "acceso_rechazado", {})
            raise ReglaError("Usuario o contraseña incorrectos.", 401)
        if pet["remoto"] and str(b.get("clave", "")) == self.clave_inicial:     # la contraseña demo es conocida
            raise ReglaError("Desde otro equipo no se permite la contraseña inicial. "
                             "Cámbiala primero en la computadora (botón Acceso).", 403)
        como = "contraseña"
        if r["mfa_secreto"]:                     # segundo factor activado para esta persona
            texto = str(b.get("codigo") or "").strip()
            if not texto:
                return Respuesta({"mfa": True, "error": "Escribe el código de 6 dígitos de tu aplicación de autenticación."}, 401)
            paso = ses.verificar(r["mfa_secreto"], texto, r["mfa_ultimo"])
            resto = None if paso is not None else ses.usar_respaldo(r["mfa_respaldo"], texto)
            if paso is None and resto is None:
                self.intentos[nombre] = fallos + [time.time()]
                with nucleo.transaccion(con):
                    nucleo.registrar(con, nombre, "acceso_rechazado", {"motivo": "código de segundo factor"})
                return Respuesta({"mfa": True, "error": "Código incorrecto, vencido o ya usado."}, 401)
            with nucleo.transaccion(con):
                if paso is not None:
                    con.execute("UPDATE usuario SET mfa_ultimo=? WHERE id=?", (paso, r["id"]))
                    como = "contraseña y código"
                else:
                    con.execute("UPDATE usuario SET mfa_respaldo=? WHERE id=?", (resto, r["id"]))
                    como = "contraseña y código de respaldo"
        self.intentos.pop(nombre, None)
        token = secrets.token_urlsafe(32)
        self.sesiones[token] = {"nombre": r["nombre"], "expira": time.time() + ses.DURACION, "remoto": pet["remoto"]}
        with nucleo.transaccion(con):
            nucleo.registrar(con, nombre, "acceso", {"con": como, "desde": "otro equipo" if pet["remoto"] else "este equipo"})
        cookie = f"sesion={token}; HttpOnly; SameSite=Strict; Max-Age={ses.DURACION}; Path=/" + ("; Secure" if self.https else "")
        return Respuesta({"nombre": r["nombre"], "rol": r["rol"]}, cabeceras=[("Set-Cookie", cookie)])

    def salir(self, con, u, b, pet):
        self.sesiones.pop(pet["token"], None)
        self.conversaciones.pop(pet["token"], None)
        return {"ok": True}

    def menu(self, con, u, b, pet):
        mods = []
        for mid, titulo in MODULOS:
            vistas = [{"id": k, "titulo": v["titulo"], "filtros": [_campo(con, c) for c in v["filtros"]], "nota": v["nota"],
                       "fila": [f for f in v["fila"] if f[0] in ("ver_edi", "ver_doc", "ver_pizarra", "ver_modelo") or puede(u, ACCIONES[f[0]]["permiso"])]}
                      for k, v in VISTAS.items() if v["modulo"] == mid and puede(u, v["permiso"])]
            accs = [{"id": k, "titulo": a["titulo"], "vista": k.split(".", 1)[1]} for k, a in ACCIONES.items()
                    if a["modulo"] == mid and not a["oculta"] and puede(u, a["permiso"])]
            if vistas or accs:
                mods.append({"id": mid, "titulo": titulo, "vistas": vistas, "acciones": accs})
        practica = simulacion.es_practica(con)
        if practica:
            mods = [m for m in mods if m["id"] not in simulacion.MODULOS_FUERA]
        real = db.conectar(self.ruta_db)        # el segundo factor vive en la base real, también en práctica
        try:
            mfa = bool(real.execute("SELECT mfa_secreto FROM usuario WHERE nombre=?", (u["nombre"],)).fetchone()[0])
        finally:
            real.close()
        return {"usuario": u["nombre"], "rol": nucleo.ROLES.get(u["rol"], u["rol"]), "modulos": mods, "mfa": mfa, "https": self.https,
                "ferrocarril": nucleo.parametro(con, "ferrocarril_nombre"), "ia": ia.activa(con), "practica": practica}

    def practica(self, con, u, b, pet):
        """Entrar, salir o reiniciar el modo práctica. Siempre corre con la base real (para la bitácora)."""
        sesion = self.sesiones[pet["token"]]
        que = b.get("accion")
        if que == "entrar":
            simulacion.abrir(self.ruta_db, u["nombre"]).close()
            sesion["practica"] = True
        elif que == "salir":
            sesion["practica"] = False
        elif que == "reiniciar":
            simulacion.reiniciar(self.ruta_db, u["nombre"])
            sesion["practica"] = True
        else:
            raise ReglaError("Acción desconocida.", 400)
        self.sesiones[pet["token"]] = sesion
        self.conversaciones.pop(pet["token"], None)          # la IA no mezcla conversaciones de práctica y reales
        with nucleo.transaccion(con):
            nucleo.registrar(con, u["nombre"], f"practica_{que}", {})
        return {"practica": sesion["practica"]}

    def formulario(self, con, u, b, pet):
        a = ACCIONES.get(pet["param"])
        if not a:
            raise ReglaError("Operación desconocida.", 404)
        exigir(u, a["permiso"])
        return {"titulo": a["titulo"], "nota": a["nota"], "campos": [_campo(con, c) for c in a["campos"]]}

    def ver(self, con, u, b, pet):
        v = VISTAS.get(pet["param"])
        if not v:
            raise ReglaError("Vista desconocida.", 404)
        exigir(u, v["permiso"])
        campos = [{**c, "req": False} for c in v["filtros"]]
        limpios = nucleo.limpiar(campos, {c["nombre"]: pet["consulta"].get(c["nombre"]) for c in campos})
        r = v["fn"](con, {k: val for k, val in limpios.items() if val not in (None, "")})
        if isinstance(r, list):
            r = {"filas": r}
        if pet["consulta"].get("formato") != "csv":
            return r
        columnas = [k for k in (r["filas"][0] if r["filas"] else {}) if not k.startswith("_")]
        salida = io.StringIO()
        w = csv.writer(salida)
        w.writerow(columnas)
        for f in r["filas"]:          # evita que Excel ejecute texto como fórmula
            w.writerow(["'" + x if isinstance(x, str) and x[:1] in "=+-@" else x for x in (f.get(k) for k in columnas)])
        nombre = pet["param"].replace(".", "_")
        return Respuesta("﻿" + salida.getvalue(), tipo="text/csv; charset=utf-8",
                         cabeceras=[("Content-Disposition", f'attachment; filename="{nombre}.csv"')])

    def hacer(self, con, u, b, pet):
        r = nucleo.ejecutar(con, u, pet["param"], b)
        if pet["param"] == "seguridad.mi_clave":      # con la contraseña nueva se cierran las demás sesiones
            ses.cerrar_de(con, u["nombre"], salvo_token=pet["token"])
        return r

    def acceso(self, con, u, b, pet):
        """Segundo factor y sesiones de la propia persona. Siempre en la base real, aun en modo práctica."""
        r = con.execute("SELECT * FROM usuario WHERE nombre=?", (u["nombre"],)).fetchone()
        que = b.get("accion")
        def clave_correcta():
            if not secrets.compare_digest(db.hash_clave(str(b.get("clave", "")), r["sal"]), r["hash"]):
                raise ReglaError("La contraseña no coincide.", 400)
        if que == "estado":
            n = con.execute("SELECT COUNT(*) FROM sesion WHERE usuario=? AND expira>?", (u["nombre"], time.time())).fetchone()[0]
            quedan = len(json.loads(r["mfa_respaldo"] or "[]"))
            return {"mfa": bool(r["mfa_secreto"]), "sesiones": n, "respaldo": quedan, "https": self.https}
        if que == "preparar":
            clave_correcta()
            if r["mfa_secreto"]:
                raise ReglaError("El segundo factor ya está activado. Desactívalo primero si cambiaste de teléfono.")
            secreto = ses.nuevo_secreto()
            con.execute("UPDATE usuario SET mfa_pendiente=? WHERE id=?", (secreto, r["id"]))
            return {"secreto": ses.agrupar(secreto), "enlace": ses.enlace(secreto, u["nombre"])}
        if que == "confirmar":
            paso = ses.verificar(r["mfa_pendiente"], b.get("codigo"))
            if paso is None:
                raise ReglaError("El código no coincide. Revisa que la hora del teléfono sea correcta y escribe el código que se ve ahora.", 400)
            claros, guardados = ses.codigos_respaldo()
            with nucleo.transaccion(con):
                con.execute("UPDATE usuario SET mfa_secreto=mfa_pendiente, mfa_pendiente=NULL, mfa_ultimo=?, mfa_respaldo=? WHERE id=?",
                            (paso, guardados, r["id"]))
                nucleo.registrar(con, u["nombre"], "mfa_activar", {})
            return {"respaldo": claros, "mensaje": "Segundo factor activado. Guarda los códigos de respaldo en un lugar seguro."}
        if que == "quitar":
            clave_correcta()
            if r["mfa_secreto"] and ses.verificar(r["mfa_secreto"], b.get("codigo")) is None \
                    and ses.usar_respaldo(r["mfa_respaldo"], b.get("codigo")) is None:
                raise ReglaError("Escribe un código válido de tu aplicación (o uno de respaldo).", 400)
            with nucleo.transaccion(con):
                con.execute("UPDATE usuario SET mfa_secreto=NULL, mfa_pendiente=NULL, mfa_ultimo=NULL, mfa_respaldo=NULL WHERE id=?", (r["id"],))
                nucleo.registrar(con, u["nombre"], "mfa_quitar", {"por": "la misma persona"})
            return {"mensaje": "Segundo factor desactivado. Desde ahora basta la contraseña."}
        if que == "cerrar_otras":
            n = ses.cerrar_de(con, u["nombre"], salvo_token=pet["token"])
            with nucleo.transaccion(con):
                nucleo.registrar(con, u["nombre"], "sesiones_cerrar", {"cerradas": n})
            return {"mensaje": f"Se cerraron {n} sesión(es) en otros equipos o navegadores." if n else "No tenías otras sesiones abiertas."}
        raise ReglaError("Acción desconocida.", 400)

    def patio_grafico(self, con, u, b, pet):
        exigir(u, "ver")
        e = pet["consulta"].get("estacion")
        return patio.patio_grafico(con, int(e) if e else None)

    def carro(self, con, u, b, pet):
        exigir(u, "ver")
        return patio.detalle_carro(con, pet["param"])

    def tren(self, con, u, b, pet):
        exigir(u, "ver")
        try:
            ident = int(pet["param"])
        except ValueError:
            raise ReglaError("Tren inexistente.", 404)
        return patio.detalle_tren(con, ident)

    def buscar(self, con, u, b, pet):
        exigir(u, "ver")
        return patio.buscar_global(con, pet["consulta"].get("q", ""))

    def ayuda(self, con, u, b, pet):
        return asistente.contenido(u)

    def preguntar(self, con, u, b, pet):
        return asistente.responder(con, u, b.get("pregunta"), b.get("pantalla", ""))

    def avisos(self, con, u, b, pet):
        return {"alertas": alertas.alertas(con, u)}

    def preguntar_ia(self, con, u, b, pet):
        historia = self.conversaciones.get(pet["token"])
        if historia is None or len(historia) > ia.MAX_MENSAJES:
            historia = self.conversaciones[pet["token"]] = []
        return ia.responder(con, u, b.get("pregunta"), str(b.get("pantalla", ""))[:60], historia)

    def reiniciar_ia(self, con, u, b, pet):
        self.conversaciones.pop(pet["token"], None)
        return {"ok": True}

    def foto(self, con, u, b, pet):
        exigir(u, "ver")
        try:
            ident = int(pet["param"])
        except ValueError:
            raise ReglaError("Foto inexistente.", 404)
        datos, tipo = inspeccion.foto(con, ident)
        return Respuesta(datos, tipo=tipo)

    def documento(self, con, u, b, pet):
        exigir(u, "documentos")
        try:
            ident = int(pet["param"])
        except ValueError:
            raise ReglaError("Documento inexistente.", 404)
        return documentos.detalle(con, ident)

    def mensaje(self, con, u, b, pet):
        exigir(u, "edi")
        return edi.detalle(con, int(pet["param"]))

    def carros(self, con, u, b, pet):
        exigir(u, "ver")
        q = pet["consulta"]
        if q.get("ids") is not None:
            try:
                ids = [int(x) for x in q["ids"].split(",") if x.strip()]
            except ValueError:
                raise ReglaError("Lista de carros no válida.", 400)
            return {"carros": equipo.carros(con, ids=ids)}
        e = q.get("estacion")
        if e and not e.isdigit():
            raise ReglaError("Estación no válida.", 400)
        return equipo.datos(con, int(e) if e else None)

    def modelos_carro(self, con, u, b, pet):
        exigir(u, "ver")
        sql = "SELECT * FROM modelo_carro" + ("" if pet["consulta"].get("todos") else " WHERE activo=1") + " ORDER BY tipo, nombre"
        return {"modelos": [modelos_carro.ficha_modelo(m) for m in con.execute(sql)], "guias": modelos_carro.GUIAS,
                "tipos": modelos_carro.TIPOS, "referencia": modelos_carro.REFERENCIA}

    def recorrido(self, con, u, b, pet):
        exigir(u, "ver")
        q = pet["consulta"]
        return recorrido.recorridos(con, q.get("estado") or "activos", q.get("orden") or "id")

    def tablero(self, con, u, b, pet):
        exigir(u, "ver")
        return tablero.calcular(con, u, pet["consulta"], ruta_db=self.ruta_db)

    def pizarra(self, con, u, b, pet):
        exigir(u, "ver")
        try:
            ident = int(pet["param"])
        except ValueError:
            raise ReglaError("Esa pizarra no existe.", 404)
        return pizarras.leer(con, pizarras.una_pizarra(con, ident), u)

    def edi_comparar(self, con, u, b, pet):
        exigir(u, "edi")
        try:
            return edi.comparar_mensajes(con, int(pet["consulta"].get("a", "")), int(pet["consulta"].get("b", "")))
        except ValueError:
            raise ReglaError("Elige los dos mensajes que quieres comparar.", 400)

    def resolver(self, metodo, ruta):
        fijas = {("POST", "/api/entrar"): (self.entrar, True), ("POST", "/api/practica"): (self.practica, False), ("POST", "/api/acceso"): (self.acceso, False), ("POST", "/api/salir"): (self.salir, False),
                 ("GET", "/api/menu"): (self.menu, False), ("GET", "/api/tablero"): (self.tablero, False), ("GET", "/api/carros"): (self.carros, False), ("GET", "/api/recorrido"): (self.recorrido, False), ("GET", "/api/modelos_carro"): (self.modelos_carro, False), ("GET", "/api/edi_comparar"): (self.edi_comparar, False), ("GET", "/api/patio"): (self.patio_grafico, False),
                 ("GET", "/api/buscar"): (self.buscar, False),
                 ("GET", "/api/ayuda"): (self.ayuda, False), ("GET", "/api/alertas"): (self.avisos, False), ("POST", "/api/asistente"): (self.preguntar, False),
                 ("POST", "/api/ia"): (self.preguntar_ia, False), ("POST", "/api/ia/reiniciar"): (self.reiniciar_ia, False)}
        if (metodo, ruta) in fijas:
            return (*fijas[(metodo, ruta)], "")
        for m, prefijo, fn in (("GET", "/api/formulario/", self.formulario), ("GET", "/api/vista/", self.ver),
                               ("POST", "/api/accion/", self.hacer), ("GET", "/api/edi/", self.mensaje),
                               ("GET", "/api/foto/", self.foto), ("GET", "/api/carro/", self.carro),
                               ("GET", "/api/tren/", self.tren), ("GET", "/api/documento/", self.documento),
                               ("GET", "/api/pizarra/", self.pizarra)):
            if metodo == m and ruta.startswith(prefijo) and len(ruta) > len(prefijo):
                return fn, False, ruta[len(prefijo):]
        return None

    def atender(self, metodo, url, cabeceras, leer, remoto=False):
        """Devuelve una Respuesta. «leer(n)» lee n bytes del cuerpo."""
        partes = urlsplit(url)
        ruta = unquote(partes.path)
        if metodo == "GET" and ruta in ESTATICOS:
            archivo, tipo = ESTATICOS[ruta]
            if not (WEB / archivo).is_file():          # el logo es opcional
                return Respuesta({"error": "No existe."}, 404)
            if not tipo.startswith("image/"):
                tipo += "; charset=utf-8"
            if marca_neutral():
                if archivo == "logo.png":
                    return Respuesta({"error": "No existe."}, 404)
                if archivo == "marca.css":
                    return Respuesta("/* versión pública: sin colores de marca */", tipo=tipo)
                if archivo in NEUTRAL:
                    texto = (WEB / archivo).read_text(encoding="utf-8")
                    for viejo, nuevo in NEUTRAL[archivo]:
                        texto = texto.replace(viejo, nuevo)
                    return Respuesta(texto, tipo=tipo)
            return Respuesta((WEB / archivo).read_bytes(), tipo=tipo)
        destino = self.resolver(metodo, ruta)
        if not destino:
            return Respuesta({"error": "No existe."}, 404)
        funcion, publico, param = destino
        cuerpo = {}
        if metodo == "POST":
            if not (cabeceras.get("Content-Type") or "").startswith("application/json"):
                return Respuesta({"error": "Se requiere JSON."}, 415)
            try:
                largo = int(cabeceras.get("Content-Length") or 0)
            except ValueError:
                return Respuesta({"error": "Solicitud inválida."}, 400)
            if not 0 <= largo <= MAXIMO:
                return Respuesta({"error": "Solicitud demasiado grande."}, 413)
            try:
                cuerpo = json.loads(leer(largo) or b"{}")
                assert isinstance(cuerpo, dict)
            except Exception:
                return Respuesta({"error": "JSON inválido."}, 400)
        galleta = SimpleCookie()
        try:
            galleta.load(cabeceras.get("Cookie") or "")
        except Exception:
            pass
        token = galleta["sesion"].value if "sesion" in galleta else None
        sesion = self.sesiones.get(token)         # las vencidas se borran al consultarlas
        pet = {"param": param, "token": token, "remoto": remoto, "consulta": {k: v[0] for k, v in parse_qs(partes.query).items()}}
        con = None
        try:
            con = db.conectar(self.ruta_db)
            usuario = None
            if sesion:      # el puesto y la baja se revisan en cada petición
                r = con.execute("SELECT nombre, rol FROM usuario WHERE nombre=? AND activo=1", (sesion["nombre"],)).fetchone()
                usuario = dict(r) if r else None
            if not publico and not usuario:
                return Respuesta({"error": "Inicia sesión."}, 401)
            if usuario and sesion.get("practica") and funcion not in (self.practica, self.salir, self.acceso):
                clave = param if funcion in (self.ver, self.hacer, self.formulario) else ""
                if clave.split(".", 1)[0] in simulacion.MODULOS_FUERA:
                    return Respuesta({"error": "Seguridad y Utilerías no se usan en modo práctica: sal de la práctica primero."}, 403)
                con.close(); con = None
                con = simulacion.abrir(self.ruta_db, usuario["nombre"])
            r = funcion(con, usuario, cuerpo, pet)
            return r if isinstance(r, Respuesta) else Respuesta(r)
        except ReglaError as e:
            return Respuesta({"error": str(e)}, e.codigo)
        except sqlite3.OperationalError as e:
            if "locked" in str(e) or "busy" in str(e):
                return Respuesta({"error": "La base está ocupada; intenta de nuevo."}, 503)
            logging.getLogger("ferro").exception("Error de base de datos")
            return Respuesta({"error": "Error interno; quedó registrado en la consola."}, 500)
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError, IndexError, sqlite3.Error):
            logging.getLogger("ferro").warning("Solicitud inválida en %s", ruta, exc_info=True)
            return Respuesta({"error": "Datos incompletos o inválidos."}, 400)
        finally:
            if con:
                con.close()

def _red_local(texto):
    """¿Es una dirección numérica de red local (o de este mismo equipo)?"""
    try:
        return ipaddress.ip_address(texto).is_private
    except ValueError:
        return False

def respaldar_periodicamente(base, cada_segundos=3600):
    """Hilo de fondo: revisa cada hora si toca la copia automática diaria."""
    def ciclo():
        while True:
            try:
                hecha = respaldos.respaldo_diario(base)
                if hecha:
                    logging.getLogger("ferro").info("Respaldo automático: %s", hecha.name)
            except Exception:
                logging.getLogger("ferro").exception("No se pudo hacer el respaldo automático")
            time.sleep(cada_segundos)
    hilo = threading.Thread(target=ciclo, name="respaldos", daemon=True)
    hilo.start()
    return hilo

def crear_servidor(ruta_db=None, clave_demo=None, puerto=8000, red=False, respaldo_automatico=True, https=None,
                   publico=None, clave_admin=None):
    """Por defecto solo escucha en este equipo. Con red=True admite teléfonos de la misma red local.
    https=(certificado, llave) cifra la conexión (ver certificado.py).
    publico=[nombres] es la versión en internet detrás de un proxy que pone el HTTPS (Render, por ejemplo): solo
    acepta esos nombres de sitio, toda conexión cuenta como remota y la galleta va con «Secure»."""
    app = Aplicacion(ruta_db, clave_demo, clave_admin)
    app.https = bool(https or publico)
    publico = {n.strip().lower() for n in publico or [] if n.strip()}
    if respaldo_automatico:
        respaldar_periodicamente(Path(ruta_db or os.environ.get("FERRO_DB", "ferro2.db")).resolve())

    class Manejador(BaseHTTPRequestHandler):
        server_version, sys_version, timeout = f"FerroGestion/{VERSION}", "", 30

        def _enviar(self, r):
            self.send_response(r.estado)
            if publico:
                self.send_header("Strict-Transport-Security", "max-age=31536000")
            for k, v in [("Content-Type", r.tipo), ("Content-Length", str(len(r.cuerpo))), ("Cache-Control", "no-store"),
                         ("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'"),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                         ("Permissions-Policy", "camera=(self), geolocation=(self), microphone=()"), *r.cabeceras]:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(r.cuerpo)

        def _atender(self, metodo):
            if publico:
                return self._atender_publico(metodo)
            puerto_real = self.server.server_address[1]
            cliente = self.client_address[0]
            anfitrion, _, p = (self.headers.get("Host") or "").rpartition(":")
            # solo nombres locales o direcciones numéricas: un sitio externo no puede hacerse pasar (DNS rebinding)
            permitido = anfitrion in ("127.0.0.1", "localhost") or (red and _red_local(anfitrion))
            if p != str(puerto_real) or not permitido or not _red_local(cliente):
                return self._enviar(Respuesta({"error": "Dirección no permitida."}, 403))
            try:
                r = app.atender(metodo, self.path, self.headers, self.rfile.read,
                                remoto=not ipaddress.ip_address(cliente).is_loopback)
            except Exception:
                logging.getLogger("ferro").exception("Error interno")
                r = Respuesta({"error": "Error interno; quedó registrado en la consola."}, 500)
            self._enviar(r)

        def _atender_publico(self, metodo):
            if metodo == "GET" and self.path == "/salud":      # revisión interna del proveedor; no muestra datos
                return self._enviar(Respuesta({"ok": True}))
            anfitrion = (self.headers.get("Host") or "").split(":")[0].lower()
            if anfitrion not in publico:
                return self._enviar(Respuesta({"error": "Dirección no permitida."}, 403))
            if (self.headers.get("X-Forwarded-Proto") or "https") != "https":
                return self._enviar(Respuesta({"error": "Usa la dirección con https://."}, 403))
            try:
                r = app.atender(metodo, self.path, self.headers, self.rfile.read, remoto=True)
            except Exception:
                logging.getLogger("ferro").exception("Error interno")
                r = Respuesta({"error": "Error interno; quedó registrado en la consola."}, 500)
            self._enviar(r)

        def do_GET(self):
            self._atender("GET")

        def do_POST(self):
            self._atender("POST")

        def log_message(self, *args):
            pass

    class Servidor(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = os.name != "nt"

        def handle_error(self, peticion, cliente):
            if isinstance(sys.exc_info()[1], (ssl.SSLError, ConnectionError, TimeoutError)):
                return                  # p. ej. alguien abrió http:// en el puerto cifrado: no ensucia la consola
            super().handle_error(peticion, cliente)

    servidor = Servidor(("0.0.0.0" if red or publico else "127.0.0.1", puerto), Manejador)
    if https:
        # el saludo TLS se hace en el hilo de cada conexión, no en el que acepta: un cliente lento no detiene a los demás
        servidor.socket = certificado.contexto(*https).wrap_socket(servidor.socket, server_side=True, do_handshake_on_connect=False)
    return servidor
