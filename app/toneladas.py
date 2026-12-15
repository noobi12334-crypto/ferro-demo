"""Toneladas-kilómetro: peso de cada guía por la distancia que recorre por vía.

La distancia sale del catálogo «Distancias». Si dos estaciones no tienen una distancia directa, se suma por la ruta
más corta entre las distancias capturadas (por ejemplo Progreso – Cancún = Progreso – Poxilá + Poxilá – Cancún).
"""
import heapq
from .nucleo import C, filas, vista

class Distancias:
    """Grafo de distancias capturadas; calcula la ruta más corta y la recuerda."""
    def __init__(self, con):
        self.vecinos, self.memoria = {}, {}
        for d in con.execute("SELECT origen_id, destino_id, km FROM distancia"):
            for a, b in ((d["origen_id"], d["destino_id"]), (d["destino_id"], d["origen_id"])):
                self.vecinos.setdefault(a, []).append((b, d["km"]))

    def km(self, a, b):
        if not a or not b:
            return None
        if a == b:
            return 0.0
        if (a, b) not in self.memoria:
            mejor, cola = {a: 0.0}, [(0.0, a)]
            while cola:
                dist, x = heapq.heappop(cola)
                if x == b:
                    break
                if dist > mejor.get(x, float("inf")):
                    continue
                for y, km in self.vecinos.get(x, []):
                    if dist + km < mejor.get(y, float("inf")):
                        mejor[y] = dist + km
                        heapq.heappush(cola, (mejor[y], y))
            self.memoria[(a, b)] = self.memoria[(b, a)] = (round(mejor[b], 1) if b in mejor else None)
        return self.memoria[(a, b)]

AGRUPAR = [("cliente", "Cliente que paga"), ("ruta", "Origen y destino"), ("mercancia", "Mercancía"), ("mes", "Mes"), ("guia", "Cada guía")]

def guias_con_tkm(con, f):
    """Guías cargadas y vigentes o cerradas en el rango, con toneladas, km y toneladas-km (None si falta la distancia)."""
    dist = Distancias(con)
    out = []
    for g in filas(con, """SELECT g.*, p.codigo pag, p.nombre pnom, o.codigo o, d.codigo d, m.descripcion merc FROM guia g
            LEFT JOIN cliente p ON p.id=g.pagador_id LEFT JOIN estacion o ON o.id=g.origen_id LEFT JOIN estacion d ON d.id=g.destino_id
            LEFT JOIN mercancia m ON m.stcc=g.stcc
            WHERE g.cargado=1 AND g.estado NOT IN ('borrador','anulada') AND g.fecha BETWEEN ? AND ? ORDER BY g.fecha, g.id""",
                   f.get("desde") or "0000-01-01", f.get("hasta") or "9999-12-31"):
        t = (g["peso_kg"] or 0) / 1000
        km = dist.km(g["origen_id"], g["destino_id"])
        out.append({**g, "t": t, "km": km, "tkm": None if km is None else t * km})
    return out

@vista("reportes", "toneladas_km", "Toneladas-kilómetro",
       filtros=[C("agrupar", "Agrupar por", opciones=AGRUPAR), C("desde", "Desde", "fecha"), C("hasta", "Hasta", "fecha")],
       nota="Toneladas-km = peso de la guía en toneladas × kilómetros por vía entre su origen y su destino. Cuenta las guías cargadas "
            "que no están anuladas ni en borrador. Las distancias salen de Catálogos → Distancias; varias son aproximadas.")
def toneladas_km(con, f):
    guias = guias_con_tkm(con, f)
    modo = f.get("agrupar") or "cliente"
    sin = [g for g in guias if g["km"] is None]
    total_t, total_tkm = sum(g["t"] for g in guias), sum(g["tkm"] or 0 for g in guias)
    resumen = [("Guías", len(guias)), ("Toneladas", f"{total_t:,.1f}"), ("Toneladas-km", f"{total_tkm:,.0f}"),
               ("Sin distancia capturada", len(sin))]
    if modo == "guia":
        return {"resumen": resumen, "filas": [
            {"Guía": g["numero"], "Fecha": g["fecha"], "Paga": g["pag"] or "", "Ruta": f"{g['o'] or '?'} → {g['d'] or '?'}",
             "Mercancía": g["merc"] or g["stcc"] or "", "Toneladas": round(g["t"], 1),
             "Km": "FALTA" if g["km"] is None else g["km"], "Toneladas-km": "" if g["tkm"] is None else round(g["tkm"])} for g in guias]}
    clave = {"cliente": lambda g: g["pnom"] or "sin cliente", "ruta": lambda g: f"{g['o'] or '?'} → {g['d'] or '?'}",
             "mercancia": lambda g: g["merc"] or g["stcc"] or "sin mercancía", "mes": lambda g: (g["fecha"] or "")[:7]}[modo]
    grupos = {}
    for g in guias:
        x = grupos.setdefault(clave(g), {"n": 0, "t": 0.0, "tkm": 0.0, "t_con_km": 0.0, "sin": 0})
        x["n"] += 1; x["t"] += g["t"]
        if g["tkm"] is None:
            x["sin"] += 1
        else:
            x["tkm"] += g["tkm"]; x["t_con_km"] += g["t"]
    titulo = dict(AGRUPAR)[modo]
    filas_ = [{titulo: k, "Guías": x["n"], "Toneladas": round(x["t"], 1),
               "Km promedio": round(x["tkm"] / x["t_con_km"]) if x["t_con_km"] else "",
               "Toneladas-km": round(x["tkm"]), "Participación (%)": round(100 * x["tkm"] / total_tkm, 1) if total_tkm else 0,
               "Guías sin distancia": x["sin"]}
              for k, x in sorted(grupos.items(), key=lambda kv: (-kv[1]["tkm"], kv[0]) if modo != "mes" else (kv[0],))]
    return {"resumen": resumen, "filas": filas_}
