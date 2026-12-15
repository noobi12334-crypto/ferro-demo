"""Mapa de la red: esquema de tramos y terminales con los indicadores de cada una.

El dibujo es un ESQUEMA aproximado (coordenadas de las ciudades), no un plano a escala de la vía.
"""
from datetime import datetime, timezone
from .nucleo import filas, vista

# Longitud y latitud aproximadas de los puntos que nombran los tramos (información geográfica pública)
CIUDADES = {"Palenque": (-91.98, 17.51), "Escárcega": (-90.74, 18.61), "Calkiní": (-90.05, 20.37), "Mérida": (-89.62, 20.97),
            "Poxilá": (-89.75, 20.88), "Progreso": (-89.66, 21.28), "Izamal": (-89.02, 20.93), "Cancún": (-86.85, 21.16),
            "Tulum": (-87.46, 20.21), "Chetumal": (-88.30, 18.50)}
TERMINAL_EN = {"PAL": "Palenque", "POX": "Poxilá", "PRG": "Progreso", "CUN": "Cancún", "CTM": "Chetumal"}
ANCHO, ALTO, MARGEN = 900, 700, 90
_LON, _LAT = (-92.1, -86.7), (17.3, 21.45)

def _xy(lon, lat):
    x = MARGEN + (lon - _LON[0]) / (_LON[1] - _LON[0]) * (ANCHO - 2 * MARGEN)
    y = MARGEN + (_LAT[1] - lat) / (_LAT[1] - _LAT[0]) * (ALTO - 2 * MARGEN)
    return round(x, 1), round(y, 1)

def _ciudad(nombre):
    for k, v in CIUDADES.items():
        if nombre and k.lower() in nombre.lower():
            return v
    return None

def indicadores(con):
    """Una entrada por estación con vías o terminal de la red: carros, estado, ocupación, permanencia y demoras."""
    from .comercial import calcular_demoras
    en_demora = {d["carro_id"] for d in calcular_demoras(con) if d["Liberado"] == "en curso" and d["Cobrables"] > 0}
    ahora = datetime.now(timezone.utc)
    out = []
    for e in filas(con, "SELECT * FROM estacion ORDER BY id"):
        largo = con.execute("SELECT COALESCE(SUM(longitud_m),0) m, COUNT(*) n FROM via WHERE estacion_id=?", (e["id"],)).fetchone()
        carros = filas(con, """SELECT c.* FROM carro c JOIN via v ON v.id=c.via_id WHERE v.estacion_id=? AND c.en_linea=1""", e["id"])
        if not largo["n"] and e["codigo"] not in TERMINAL_EN:
            continue
        ids = [c["id"] for c in carros]
        marcas = ",".join("?" * len(ids)) or "NULL"
        retenidos = con.execute(f"SELECT COUNT(DISTINCT carro_id) FROM retencion WHERE liberada_en IS NULL AND carro_id IN ({marcas})",
                                ids).fetchone()[0]
        peligrosos = sum(1 for c in carros if c["cargado"] and con.execute(
            """SELECT 1 FROM guia g JOIN mercancia m ON m.stcc=g.stcc WHERE m.peligrosa=1 AND g.inicial=? AND g.numero_carro=?
               AND g.estado IN ('activa','emitida','recibida_edi')""", (c["inicial"], c["numero"])).fetchone())
        dias = []
        for c in carros:
            try:
                dias.append((ahora - datetime.fromisoformat(c["llegada"])).total_seconds() / 86400)
            except (TypeError, ValueError):
                pass
        ocupado = sum(c["longitud_m"] for c in carros)
        out.append({"id": e["id"], "codigo": e["codigo"], "nombre": e["nombre"], "tipo": e["tipo"], "vias": largo["n"],
                    "carros": len(carros), "cargados": sum(1 for c in carros if c["cargado"]),
                    "vacios": sum(1 for c in carros if not c["cargado"]), "retenidos": retenidos,
                    "mal_orden": sum(1 for c in carros if c["mal_orden"]), "peligrosos": peligrosos,
                    "ocupacion": round(100 * ocupado / largo["m"]) if largo["m"] else 0,
                    "permanencia": round(sum(dias) / len(dias), 1) if dias else None,
                    "demora": sum(1 for i in ids if i in en_demora)})
    return out

def mapa(con, datos):
    tramos = []
    for t in filas(con, "SELECT * FROM tramo ORDER BY id"):
        a, b = _ciudad(t["origen"]), _ciudad(t["destino"])
        if a and b:
            tramos.append({"codigo": t["codigo"], "nombre": t["nombre"], "carga": bool(t["carga"]), "puntos": [_xy(*a), _xy(*b)]})
    terminales, fuera = [], []
    for d in datos:
        lugar = TERMINAL_EN.get(d["codigo"])
        if lugar:
            x, y = _xy(*CIUDADES[lugar])
            terminales.append({**d, "x": x, "y": y, "lugar": lugar})
        else:
            fuera.append(d["codigo"])
    usadas = {x["lugar"] for x in terminales}
    ciudades = [{"nombre": n, "x": _xy(*c)[0], "y": _xy(*c)[1]} for n, c in CIUDADES.items() if n not in usadas]
    return {"ancho": ANCHO, "alto": ALTO, "tramos": tramos, "terminales": terminales, "ciudades": ciudades, "sin_ubicacion": fuera}

@vista("red", "mapa", "Mapa y tablero",
       nota="Esquema aproximado de la red, no a escala. Toca una terminal para abrir su patio. "
            "Permanencia: días promedio desde que llegaron los carros que hoy están ahí.")
def mapa_y_tablero(con, f):
    datos = indicadores(con)
    filas_ = [{"Terminal": d["codigo"], "Nombre": d["nombre"], "Carros": d["carros"], "Cargados": d["cargados"], "Vacíos": d["vacios"],
               "Con retención": d["retenidos"], "Mal orden": d["mal_orden"], "Peligrosos": d["peligrosos"],
               "Ocupación de vías (%)": d["ocupacion"], "Permanencia (días)": "" if d["permanencia"] is None else d["permanencia"],
               "En demora": d["demora"]} for d in datos]
    total = lambda k: sum(d[k] for d in datos)
    return {"filas": filas_, "mapa": mapa(con, datos),
            "resumen": [("Carros en la red", total("carros")), ("Cargados", total("cargados")), ("Con retención", total("retenidos")),
                        ("Peligrosos", total("peligrosos")), ("En demora", total("demora"))]}
