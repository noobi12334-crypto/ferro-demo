"""Sesiones guardadas en la base y segundo factor de acceso (códigos de 6 dígitos, RFC 6238).

Las sesiones sobreviven a un reinicio del programa. En la base solo se guarda el resumen SHA-256 del
token: quien copie el archivo no puede usarlo para entrar. El segundo factor es opcional por persona y
funciona con cualquier aplicación de autenticación estándar (TOTP de 30 segundos, 6 dígitos, SHA-1),
sin enviar nada a internet.
"""
import base64, hashlib, hmac, json, secrets, sqlite3, struct, time
from urllib.parse import quote

from . import db

DURACION = 8 * 3600          # la tabla «sesion» y las columnas mfa_* del usuario se crean en db.py

def huella(token):
    return hashlib.sha256(str(token).encode()).hexdigest()

class Sesiones:
    """Se usa como un diccionario token -> {"nombre", "expira", "practica"}; cada cambio se guarda en la base."""

    def __init__(self, ruta_db):
        self.ruta_db = ruta_db

    def _con(self):
        return db.conectar(self.ruta_db)

    def get(self, token, defecto=None):
        if not token:
            return defecto
        con = self._con()
        try:
            try:
                r = con.execute("SELECT * FROM sesion WHERE huella=?", (huella(token),)).fetchone()
            except sqlite3.OperationalError:          # base sin la tabla todavía
                return defecto
            if not r:
                return defecto
            if r["expira"] < time.time():
                con.execute("DELETE FROM sesion WHERE huella=?", (r["huella"],))
                return defecto
            con.execute("UPDATE sesion SET ultimo_uso=? WHERE huella=?", (time.time(), r["huella"]))
            return {"nombre": r["usuario"], "expira": r["expira"], "practica": bool(r["practica"])}
        finally:
            con.close()

    def __getitem__(self, token):
        s = self.get(token)
        if s is None:
            raise KeyError(token)
        return s

    def __contains__(self, token):
        return self.get(token) is not None

    def __setitem__(self, token, s):
        con = self._con()
        try:
            con.execute("""INSERT INTO sesion(huella, usuario, creada, expira, practica, remoto, ultimo_uso) VALUES (?,?,?,?,?,?,?)
                           ON CONFLICT(huella) DO UPDATE SET usuario=excluded.usuario, expira=excluded.expira, practica=excluded.practica""",
                        (huella(token), s["nombre"], time.time(), s["expira"], 1 if s.get("practica") else 0,
                         1 if s.get("remoto") else 0, time.time()))
        finally:
            con.close()

    def pop(self, token, defecto=None):
        s = self.get(token, defecto)
        if token:
            con = self._con()
            try:
                con.execute("DELETE FROM sesion WHERE huella=?", (huella(token),))
            finally:
                con.close()
        return s

    def limpiar(self):
        con = self._con()
        try:
            con.execute("DELETE FROM sesion WHERE expira < ?", (time.time(),))
        finally:
            con.close()

def cerrar_de(con, usuario, salvo_token=None):
    """Cierra todas las sesiones de una persona (menos, si se indica, la que hace el cambio). Devuelve cuántas."""
    if salvo_token:
        return con.execute("DELETE FROM sesion WHERE usuario=? AND huella<>?", (usuario, huella(salvo_token))).rowcount
    return con.execute("DELETE FROM sesion WHERE usuario=?", (usuario,)).rowcount

# ---------------------------------------------------------------- segundo factor (TOTP)
PASO = 30

def nuevo_secreto():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")

def _hotp(secreto, contador):
    clave = base64.b32decode(secreto + "=" * (-len(secreto) % 8))
    d = hmac.new(clave, struct.pack(">Q", contador), hashlib.sha1).digest()
    i = d[-1] & 0x0F
    return f"{(struct.unpack('>I', d[i:i + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"

def codigo(secreto, momento=None):
    return _hotp(secreto, int((time.time() if momento is None else momento) // PASO))

def verificar(secreto, texto, ultimo_paso=None, momento=None):
    """Devuelve el paso de tiempo del código si es válido (acepta ±1 paso por desfase de reloj), o None.
    Un código ya usado (paso <= ultimo_paso) no vale otra vez."""
    texto = "".join(ch for ch in str(texto or "") if ch.isdigit())
    if len(texto) != 6 or not secreto:
        return None
    ahora_paso = int((time.time() if momento is None else momento) // PASO)
    for paso in (ahora_paso - 1, ahora_paso, ahora_paso + 1):
        if hmac.compare_digest(_hotp(secreto, paso), texto) and (ultimo_paso is None or paso > ultimo_paso):
            return paso
    return None

def enlace(secreto, usuario, emisor="FerroGestion"):
    """Enlace otpauth:// que entienden las aplicaciones de autenticación (para escribirlo o copiarlo)."""
    return (f"otpauth://totp/{quote(emisor)}:{quote(usuario)}?secret={secreto}&issuer={quote(emisor)}"
            f"&algorithm=SHA1&digits=6&period={PASO}")

def agrupar(secreto):
    return " ".join(secreto[i:i + 4] for i in range(0, len(secreto), 4))

def codigos_respaldo(n=8):
    """Códigos de un solo uso para entrar si se pierde el teléfono. Se muestran una vez; se guarda su resumen."""
    claros = [f"{secrets.randbelow(10 ** 10):010d}" for _ in range(n)]
    claros = [f"{c[:5]}-{c[5:]}" for c in claros]
    return claros, json.dumps([huella(c.replace("-", "")) for c in claros])

def usar_respaldo(guardados, texto):
    """Si el texto es un código de respaldo válido, devuelve la lista restante (JSON); si no, None."""
    limpio = "".join(ch for ch in str(texto or "") if ch.isdigit())
    if len(limpio) != 10:
        return None
    lista = json.loads(guardados or "[]")
    h = huella(limpio)
    for x in lista:
        if hmac.compare_digest(x, h):
            lista.remove(x)
            return json.dumps(lista)
    return None
