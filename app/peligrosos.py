"""Materiales peligrosos: clases ONU, separación al formar trenes y hoja de emergencia para la tripulación.

Las reglas de separación son SIMPLIFICADAS para el prototipo: no sustituyen la NOM aplicable ni el reglamento de
transporte de materiales peligrosos. Deben revisarse con el área de seguridad antes de usarse en operación.
"""
import re
from .nucleo import C, filas, fuente, vista

CLASES = [("1", "1 · Explosivos"), ("2.1", "2.1 · Gas inflamable"), ("2.2", "2.2 · Gas no inflamable, no tóxico"),
          ("2.3", "2.3 · Gas tóxico"), ("3", "3 · Líquido inflamable"), ("4.1", "4.1 · Sólido inflamable"),
          ("4.2", "4.2 · Combustión espontánea"), ("4.3", "4.3 · Peligroso en contacto con agua"), ("5.1", "5.1 · Comburente (oxidante)"),
          ("5.2", "5.2 · Peróxido orgánico"), ("6.1", "6.1 · Tóxico"), ("6.2", "6.2 · Infeccioso"), ("7", "7 · Radiactivo"),
          ("8", "8 · Corrosivo"), ("9", "9 · Misceláneo")]
NOMBRE_CLASE = dict(CLASES)
GRUPOS = [("I", "I · Alto peligro"), ("II", "II · Peligro medio"), ("III", "III · Peligro bajo")]
ONU = re.compile(r"^\d{4}$")
GRE = re.compile(r"^\d{3}$")

# Pares de clases que NO deben ir en carros contiguos (hace falta al menos un carro sin peligrosos entre ellos).
_SEPARAR = {
    "2.1": {"2.3", "5.1", "5.2"},
    "2.3": {"2.1", "3", "4.1", "4.2", "4.3", "5.1", "5.2", "8"},
    "3": {"2.3", "5.1", "5.2"},
    "4.1": {"2.3", "5.1", "5.2"}, "4.2": {"2.3", "5.1", "5.2"}, "4.3": {"2.3", "5.1", "5.2", "8"},
    "5.1": {"2.1", "2.3", "3", "4.1", "4.2", "4.3", "5.2"},
    "5.2": {"2.1", "2.3", "3", "4.1", "4.2", "4.3", "5.1", "8"},
    "8": {"2.3", "4.3", "5.2"},
}

def incompatibles(a, b):
    """a y b son clases (principal o secundaria). Explosivos (1) se separan de cualquier otro peligroso."""
    if not a or not b:
        return False
    if a == "1" or b == "1":
        return True
    return b in _SEPARAR.get(a, set()) or a in _SEPARAR.get(b, set())

def normalizar_mercancia(d):
    """Valida los datos ONU de una mercancía del catálogo. Devuelve un texto de error o None."""
    if d.get("onu"):
        d["onu"] = d["onu"].upper().replace("UN", "").replace("NA", "").strip()
    if not d.get("peligrosa"):
        return "Marca «Peligrosa» para capturar número ONU y clase." if d.get("onu") or d.get("clase") else None
    for k, t in (("onu", "el número ONU (4 dígitos)"), ("nombre_envio", "el nombre de envío"), ("clase", "la clase de riesgo"),
                 ("gre", "la guía GRE (3 dígitos)")):
        if not d.get(k):
            return f"Una mercancía peligrosa necesita {t}."
    if not ONU.match(d["onu"]):
        return "El número ONU debe tener 4 dígitos, por ejemplo 1203."
    if not GRE.match(d["gre"]):
        return "La guía GRE debe tener 3 dígitos, por ejemplo 128."
    if d.get("riesgo_secundario") == d["clase"]:
        d["riesgo_secundario"] = None
    return None

def _clases(m):
    return [x for x in (m["clase"], m["riesgo_secundario"]) if x]

def peligro_de(con, stcc):
    if not stcc:
        return None
    return con.execute("SELECT * FROM mercancia WHERE stcc=? AND peligrosa=1", (stcc,)).fetchone()

def etiqueta(m):
    if not m:
        return ""
    sec = f" ({m['riesgo_secundario']})" if m["riesgo_secundario"] else ""
    return f"UN{m['onu'] or '????'} · Clase {m['clase'] or '?'}{sec}"

def revisar_tren(con, tren_id):
    """Revisa la composición de un tren. Devuelve (incompatibles, avisos): listas de textos.
    incompatibles: carros peligrosos contiguos que no deben ir juntos (impiden despachar).
    avisos: carro peligroso junto a la locomotora (posición 1) cuando el tren tiene otros carros."""
    carros = filas(con, "SELECT * FROM tren_carro WHERE tren_id=? ORDER BY secuencia", tren_id)
    peligro = [peligro_de(con, c["stcc"]) if c["cargado"] else None for c in carros]
    malos, avisos = [], []
    for i in range(len(carros) - 1):
        a, b = peligro[i], peligro[i + 1]
        if a and b and any(incompatibles(x, y) for x in _clases(a) for y in _clases(b)):
            ca, cb = carros[i], carros[i + 1]
            malos.append(f"{ca['inicial']} {ca['numero']} (clase {a['clase']}) y {cb['inicial']} {cb['numero']} (clase {b['clase']}) "
                         f"van juntos en las posiciones {ca['secuencia']} y {cb['secuencia']}")
    if carros and peligro[0] and len(carros) > 1 and not all(peligro):
        c = carros[0]
        avisos.append(f"{c['inicial']} {c['numero']} ({etiqueta(peligro[0])}) va en la posición 1, junto a la locomotora")
    return malos, avisos

def texto_revision(malos, avisos):
    t = ""
    if malos:
        t += " ⚠ No deben ir juntos: " + "; ".join(malos) + ". Pon un carro sin peligrosos entre ellos antes de despachar."
    if avisos:
        t += " Aviso: " + "; ".join(avisos) + "."
    return t

# ---------------------------------------------------------------- hoja de emergencia
@fuente("trenes_salida")
def _ts(con):
    return [(r["id"], f"#{r['id']} {r['identificacion']} ({r['estado'].replace('_', ' ')})") for r in
            con.execute("SELECT * FROM tren WHERE direccion='salida' AND estado<>'anulado' ORDER BY id DESC LIMIT 50")]

def hoja_emergencia(con, f):
    tren = f.get("tren")
    if not tren:
        r = con.execute("SELECT id FROM tren WHERE direccion='salida' AND estado<>'anulado' ORDER BY id DESC LIMIT 1").fetchone()
        tren = r["id"] if r else None
    if not tren:
        return {"filas": [], "resumen": [("Tren", "ninguno")]}
    t = con.execute("SELECT * FROM tren WHERE id=?", (tren,)).fetchone()
    carros = filas(con, "SELECT * FROM tren_carro WHERE tren_id=? ORDER BY secuencia", tren)
    malos, avisos = revisar_tren(con, tren)
    out = []
    for c in carros:
        m = peligro_de(con, c["stcc"]) if c["cargado"] else None
        if not m:
            continue
        g = con.execute("""SELECT g.peso_kg, r.nombre rem FROM guia g LEFT JOIN cliente r ON r.id=g.remitente_id
                           WHERE g.numero=? AND g.inicial=? AND g.numero_carro=?""", (c["guia_numero"], c["inicial"], c["numero"])).fetchone()
        out.append({"Pos.": c["secuencia"], "Equipo": f"{c['inicial']} {c['numero']}", "ONU": f"UN{m['onu']}" if m["onu"] else "FALTA",
                    "Nombre de envío": m["nombre_envio"] or m["descripcion"], "Clase": NOMBRE_CLASE.get(m["clase"], m["clase"] or "FALTA"),
                    "Riesgo secundario": m["riesgo_secundario"] or "", "Grupo": m["grupo_embalaje"] or "",
                    "Guía GRE": m["gre"] or "FALTA", "Peso (kg)": (g["peso_kg"] if g else None) or "",
                    "Remitente": (g["rem"] if g else None) or "", "Guía": c["guia_numero"] or ""})
    revision = "Correcta" if not malos else f"{len(malos)} par(es) que no deben ir juntos"
    return {"filas": out, "resumen": [("Tren", f"#{t['id']} {t['identificacion']}"), ("Carros en el tren", len(carros)),
                                      ("Con material peligroso", len(out)), ("Separación", revision),
                                      ("Emergencias", "911")] + [("Aviso", a) for a in avisos] + [("No deben ir juntos", x) for x in malos]}

# Se registra desde patio.py, después de las otras pestañas de «Trenes e intercambio», para que quede al final.
def registrar_hoja():
    vista("trenes", "emergencia", "Hoja de emergencia", filtros=[C("tren", "Tren", "entero", opciones="trenes_salida")],
           nota="Para la tripulación: posición de cada carro con material peligroso y la guía GRE (Guía de Respuesta en Caso de "
                "Emergencia) que debe consultarse. En una emergencia: aléjate y mantente con el viento a la espalda, no toques el "
                "producto, aísla el área y llama al 911. Esta hoja no sustituye la documentación oficial del embarque.")(hoja_emergencia)
