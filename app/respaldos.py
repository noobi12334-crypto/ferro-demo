"""Respaldos de la base: copia automática diaria, copia a pedido y restauración.

Las copias se guardan junto a la base, en la carpeta «respaldos». Se usa la copia en línea de SQLite,
así que se puede respaldar con el programa abierto y sin detener a nadie.
"""
import re, sqlite3, time
from datetime import datetime, timedelta
from pathlib import Path

from .nucleo import C, ReglaError, accion, fuente, vista

CONSERVAR = 30                  # copias que se guardan; las más viejas se borran
CADA_HORAS = 24                 # cada cuánto se hace la copia automática
NOMBRE = re.compile(r"^ferro-(\d{8}-\d{6})-(auto|manual|antes)\.db$")
TIPOS = {"auto": "Automática", "manual": "A pedido", "antes": "Antes de restaurar"}

def ruta_base(con):
    """Archivo de la base abierta en esta conexión."""
    for r in con.execute("PRAGMA database_list"):
        if r["name"] == "main" and r["file"]:
            return Path(r["file"])
    raise ReglaError("Esta base no está en un archivo; no se puede respaldar.", 400)

def carpeta(base):
    return Path(base).parent / "respaldos"

def listar(base):
    """Copias existentes, de la más nueva a la más vieja."""
    d = carpeta(base)
    if not d.is_dir():
        return []
    out = []
    for p in d.iterdir():
        m = NOMBRE.match(p.name)
        if m and p.is_file():
            out.append({"archivo": p.name, "ruta": p, "fecha": datetime.strptime(m[1], "%Y%m%d-%H%M%S"),
                        "tipo": m[2], "bytes": p.stat().st_size})
    return sorted(out, key=lambda r: r["archivo"], reverse=True)

def respaldar(base, tipo="manual"):
    """Copia consistente de la base aunque otros estén escribiendo. Devuelve la ruta de la copia."""
    d = carpeta(base)
    d.mkdir(exist_ok=True)
    destino = d / f"ferro-{datetime.now():%Y%m%d-%H%M%S}-{tipo}.db"
    while destino.exists():                     # dos copias en el mismo segundo: espera al siguiente
        time.sleep(0.25)
        destino = d / f"ferro-{datetime.now():%Y%m%d-%H%M%S}-{tipo}.db"
    origen = sqlite3.connect(base, timeout=15)
    copia = sqlite3.connect(destino)
    try:
        origen.backup(copia)
    finally:
        copia.close()
        origen.close()
    depurar(base)
    return destino

def depurar(base):
    for r in listar(base)[CONSERVAR:]:
        r["ruta"].unlink(missing_ok=True)

def respaldo_diario(base):
    """Hace la copia automática si la última tiene más de CADA_HORAS. Devuelve la ruta o None."""
    if not Path(base).is_file():
        return None
    autos = [r for r in listar(base) if r["tipo"] == "auto"]
    if autos and autos[0]["fecha"] > datetime.now() - timedelta(hours=CADA_HORAS):
        return None
    return respaldar(base, "auto")

def validar(ruta):
    """Revisa que el archivo sea una base de FerroGestión sana antes de restaurarla."""
    try:
        con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ReglaError("La copia está dañada; elige otra.")
            if not con.execute("SELECT 1 FROM sqlite_master WHERE name='usuario'").fetchone():
                raise ReglaError("Ese archivo no es una base de FerroGestión.")
        finally:
            con.close()
    except sqlite3.DatabaseError:
        raise ReglaError("Ese archivo no es una base de datos válida.")

def _elegida(base, archivo):
    for r in listar(base):
        if r["archivo"] == archivo:
            return r
    raise ReglaError("Esa copia ya no existe; actualiza la lista.", 404)

def _tam(n):
    return f"{n / 1024:.0f} KB" if n < 1024 ** 2 else f"{n / 1024 ** 2:.1f} MB"

# ---------------------------------------------------------------- interfaz
@fuente("respaldos")
def _opciones(con):
    return [(r["archivo"], f"{r['fecha']:%Y-%m-%d %H:%M} · {TIPOS[r['tipo']]} · {_tam(r['bytes'])}") for r in listar(ruta_base(con))]

@vista("utilerias", "respaldos", "Respaldos", permiso="utilerias",
       nota=f"Se hace una copia automática cada {CADA_HORAS} horas mientras el programa está abierto. "
            f"Se guardan las últimas {CONSERVAR} en la carpeta «respaldos», junto a la base.")
def ver_respaldos(con, f):
    base = ruta_base(con)
    rs = listar(base)
    ultima = rs[0]["fecha"] if rs else None
    return {"filas": [{"Fecha": f"{r['fecha']:%Y-%m-%d %H:%M}", "Tipo": TIPOS[r["tipo"]], "Tamaño": _tam(r["bytes"]),
                       "Archivo": r["archivo"]} for r in rs],
            "resumen": [("Copias guardadas", len(rs)), ("Última copia", f"{ultima:%Y-%m-%d %H:%M}" if ultima else "ninguna")]}

@accion("utilerias", "respaldar", "Respaldar ahora", "utilerias", nota="Guarda una copia de toda la base en este momento.",
        transaccion=False)
def accion_respaldar(con, u, d):
    destino = respaldar(ruta_base(con), "manual")
    return {"mensaje": f"Copia guardada: {destino.name}."}

@accion("utilerias", "restaurar", "Restaurar una copia", "utilerias",
        [C("archivo", "Copia a restaurar", req=True, opciones="respaldos"),
         C("confirmo", "Entiendo que se reemplazan todos los datos actuales por los de la copia", "casilla", valor=0),
         C("motivo", "Motivo", req=True)],
        "Antes de restaurar se guarda una copia de los datos actuales («Antes de restaurar»), por si hay que volver atrás. "
        "Lo capturado después de la fecha de la copia se pierde. Pide a los demás que no capturen mientras tanto.",
        transaccion=False)
def accion_restaurar(con, u, d):
    if not d["confirmo"]:
        raise ReglaError("Marca la casilla de confirmación para restaurar.", 400)
    base = ruta_base(con)
    elegida = _elegida(base, d["archivo"])
    validar(elegida["ruta"])
    previa = respaldar(base, "antes")
    origen = sqlite3.connect(f"file:{elegida['ruta']}?mode=ro", uri=True)
    try:
        origen.backup(con)          # reemplaza el contenido de la base abierta
    finally:
        origen.close()
    from . import db
    db.preparar_personal(con); db.preparar_red(con)      # una copia vieja recibe las tablas nuevas
    con.execute("DELETE FROM sesion")                    # no revive sesiones que ya se habían cerrado
    return {"mensaje": f"Se restauró la copia del {elegida['fecha']:%Y-%m-%d %H:%M}. "
                       f"Los datos anteriores quedaron en {previa.name}. Se cerraron todas las sesiones: vuelve a entrar."}
