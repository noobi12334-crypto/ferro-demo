"""Básculas: pesajes ferroviarios, tickets, sobrepeso, diferencias contra la guía y calibración.

Reparto de responsabilidades: la báscula registra y documenta lo que encontró; Patio decide qué hacer con el carro.
Por eso un sobrepeso NO retiene ni mueve el carro: lo marca «inspección pendiente» y avisa a Patio.
Ninguna validación automática sustituye una inspección técnica autorizada.
"""
from datetime import date
from .nucleo import C, ReglaError, accion, actualizar, ahora, filas, fuente, hoy, insertar, parametro, una, vista
from .patio import carro_por_id, evento, guia_activa

TOLERANCIA_PCT = 3.0      # diferencia aceptada contra el peso de la guía (parámetro «tolerancia_peso_pct»)

@fuente("basculas")
def _basculas(con):
    return [(r["id"], f"{r['codigo']} · {r['nombre']}") for r in con.execute("SELECT * FROM bascula WHERE activa=1 ORDER BY codigo")]

def calibracion_vigente(b):
    return bool(b["proxima_calibracion"]) and b["proxima_calibracion"] >= hoy()

def tolerancia(con):
    try:
        return float(parametro(con, "tolerancia_peso_pct") or TOLERANCIA_PCT)
    except ValueError:
        return TOLERANCIA_PCT

def evaluar(con, carro, bruto_kg, tara_kg, b):
    """Calcula el pesaje sin guardarlo: neto, sobrepeso, diferencia contra la guía y observaciones."""
    if bruto_kg <= 0:
        raise ReglaError("El peso bruto debe ser mayor que cero.", 400)
    if tara_kg is None:
        tara_kg = carro["tara_kg"]
    if tara_kg is None:
        raise ReglaError("El carro no tiene tara registrada: captúrala en «Tara».", 400)
    if tara_kg > bruto_kg:
        raise ReglaError("La tara no puede ser mayor que el peso bruto.", 400)
    if b["capacidad_kg"] and bruto_kg > b["capacidad_kg"]:
        raise ReglaError(f"El peso supera la capacidad de la báscula ({b['capacidad_kg']:,} kg); revisa la captura.", 400)
    neto = bruto_kg - tara_kg
    limite = (carro["tara_kg"] or tara_kg) + carro["capacidad_kg"] if carro["capacidad_kg"] else None
    sobrepeso = max(0, bruto_kg - limite) if limite else 0
    g = guia_activa(con, carro)
    documentado = g["peso_kg"] if g and carro["cargado"] else None
    diferencia = (neto - documentado) if documentado else None
    pct = abs(diferencia) / documentado * 100 if documentado else None
    obs = []
    if sobrepeso:
        obs.append(f"Sobrepeso de {sobrepeso:,} kg sobre el límite del carro ({limite:,} kg).")
    if limite is None:
        obs.append("El carro no tiene capacidad registrada: no se pudo revisar sobrepeso.")
    if pct is not None and pct > tolerancia(con):
        obs.append(f"El neto difiere {diferencia:+,} kg ({pct:.1f} %) del peso de la guía {g['numero']}.")
    if carro["tara_kg"] and abs(tara_kg - carro["tara_kg"]) > carro["tara_kg"] * 0.02:
        obs.append(f"La tara usada ({tara_kg:,} kg) no coincide con la registrada del carro ({carro['tara_kg']:,} kg).")
    if not calibracion_vigente(b):
        obs.append("Báscula con calibración vencida o sin registrar: el pesaje queda como NO válido para cobro.")
    resultado = "sobrepeso" if sobrepeso else "con_diferencias" if obs else "correcto"
    return {"tara_kg": tara_kg, "neto_kg": neto, "limite_kg": limite, "sobrepeso_kg": sobrepeso, "guia_numero": g["numero"] if g else None,
            "peso_documentado_kg": documentado, "diferencia_kg": diferencia, "resultado": resultado,
            "valido": int(calibracion_vigente(b)), "observaciones": " ".join(obs)}

@accion("basculas", "pesar", "Registrar pesaje", "bascula",
        [C("carro_id", "Carro", "entero", True, "carros"), C("bascula_id", "Báscula", "entero", True, "basculas"),
         C("bruto_kg", "Peso bruto (kg)", "entero", True), C("tara_kg", "Tara (kg) — vacío = la registrada del carro", "entero"),
         C("segundo", "Es un segundo pesaje (repesaje)", "casilla"), C("nota", "Observaciones")],
        "Calcula el neto, revisa sobrepeso y compara contra la guía. Si hay sobrepeso, el carro queda con inspección pendiente "
        "y Patio decide qué hacer; la báscula no lo retiene.")
def pesar(con, u, d):
    c = carro_por_id(con, d["carro_id"])
    if not c["en_linea"]:
        raise ReglaError("Ese carro ya no está en línea.")
    b = una(con, "SELECT * FROM bascula WHERE id=? AND activa=1", d["bascula_id"], error="Báscula inexistente o dada de baja.")
    r = evaluar(con, c, d["bruto_kg"], d.get("tara_kg"), b)
    folio = f"{b['codigo']}-{con.execute('SELECT COUNT(*)+1 FROM pesaje WHERE bascula_id=?', (b['id'],)).fetchone()[0]:05d}"
    pid = insertar(con, "pesaje", {"folio": folio, "carro_id": c["id"], "bascula_id": b["id"], "bruto_kg": d["bruto_kg"],
        "segundo": d.get("segundo") or 0, "via_id": c["via_id"], "nota": d.get("nota"), "creado_por": u["nombre"], "creado_en": ahora(), **r})
    if c["tara_kg"] is None:
        actualizar(con, "carro", c["id"], {"tara_kg": r["tara_kg"]})
    texto = f"Ticket {folio}: bruto {d['bruto_kg']:,} kg, neto {r['neto_kg']:,} kg" + (f". {r['observaciones']}" if r["observaciones"] else ".")
    evento(con, u, c["id"], "pesaje", c["via_id"], c["via_id"], nota=texto[:300])
    if r["sobrepeso_kg"]:
        actualizar(con, "carro", c["id"], {"inspeccion_pendiente": 1})
        texto += " El carro quedó con inspección pendiente: avisa a Patio."
    return {"mensaje": f"Pesaje #{pid} guardado. " + texto, "folio": folio}

@vista("basculas", "pesajes", "Pesajes y tickets",
       filtros=[C("equipo", "Equipo (inicial y número)"), C("folio", "Folio del ticket"),
                C("resultado", "Resultado", opciones=[("correcto", "Correcto"), ("con_diferencias", "Con diferencias"), ("sobrepeso", "Sobrepeso")])],
       nota="Cada renglón es un ticket. Escribe el folio para ver uno solo e imprimirlo.")
def pesajes(con, f):
    sql = """SELECT p.*, c.inicial, c.numero, b.codigo bas FROM pesaje p JOIN carro c ON c.id=p.carro_id JOIN bascula b ON b.id=p.bascula_id WHERE 1=1"""
    args = []
    if f.get("equipo"):
        sql += " AND REPLACE(c.inicial||c.numero,' ','')=?"; args.append(f["equipo"].upper().replace(" ", "").replace("-", ""))
    if f.get("folio"):
        sql += " AND p.folio=?"; args.append(f["folio"].strip().upper())
    if f.get("resultado"):
        sql += " AND p.resultado=?"; args.append(f["resultado"])
    nombres = {"correcto": "Correcto", "con_diferencias": "Con diferencias", "sobrepeso": "SOBREPESO"}
    kg = lambda v: f"{v:,}" if v is not None else ""
    out = [{"Folio": p["folio"], "Fecha": p["creado_en"][:16].replace("T", " "), "Equipo": f"{p['inicial']} {p['numero']}", "Báscula": p["bas"],
            "Bruto kg": kg(p["bruto_kg"]), "Tara kg": kg(p["tara_kg"]), "Neto kg": kg(p["neto_kg"]), "Límite kg": kg(p["limite_kg"]),
            "Guía": p["guia_numero"] or "", "Según guía kg": kg(p["peso_documentado_kg"]), "Diferencia kg": kg(p["diferencia_kg"]),
            "Resultado": nombres.get(p["resultado"], p["resultado"]), "Válido para cobro": "Sí" if p["valido"] else "No",
            "Repesaje": "Sí" if p["segundo"] else "", "Observaciones": " ".join(x for x in (p["observaciones"], p["nota"]) if x),
            "Registró": p["creado_por"]}
           for p in con.execute(sql + " ORDER BY p.id DESC LIMIT 500", args)]
    return {"filas": out, "resumen": [("Pesajes", len(out)), ("Sobrepeso", sum(r["Resultado"] == "SOBREPESO" for r in out)),
                                      ("Con diferencias", sum(r["Resultado"] == "Con diferencias" for r in out)),
                                      ("No válidos para cobro", sum(r["Válido para cobro"] == "No" for r in out))]}

@vista("basculas", "pendientes", "Pendientes de pesaje",
       nota="Carros cargados en línea que no se han pesado desde que llegaron. Es una lista de apoyo, no una orden de pesaje.")
def pendientes(con, f):
    out = []
    for c in filas(con, """SELECT c.*, v.codigo via, e.codigo est FROM carro c JOIN via v ON v.id=c.via_id JOIN estacion e ON e.id=v.estacion_id
                           WHERE c.en_linea=1 AND c.cargado=1 AND NOT EXISTS (SELECT 1 FROM pesaje p WHERE p.carro_id=c.id
                           AND p.creado_en >= COALESCE(c.llegada,'')) ORDER BY e.codigo, v.codigo, c.posicion"""):
        g = guia_activa(con, c)
        out.append({"Equipo": f"{c['inicial']} {c['numero']}", "Estación": c["est"], "Vía": c["via"], "Tipo AAR": c["tipo_aar"] or "",
                    "Guía": g["numero"] if g else "", "Según guía kg": f"{g['peso_kg']:,}" if g and g["peso_kg"] else "",
                    "Tara registrada kg": f"{c['tara_kg']:,}" if c["tara_kg"] else "falta"})
    return {"filas": out, "resumen": [("Pendientes", len(out))]}

@vista("basculas", "basculas", "Básculas y calibración",
       nota="Una báscula con calibración vencida puede registrar pesajes, pero quedan marcados como no válidos para cobro.")
def basculas(con, f):
    out = []
    for b in filas(con, "SELECT b.*, e.codigo est FROM bascula b LEFT JOIN estacion e ON e.id=b.estacion_id ORDER BY b.codigo"):
        vigente = calibracion_vigente(b)
        dias = (date.fromisoformat(b["proxima_calibracion"]) - date.fromisoformat(hoy())).days if b["proxima_calibracion"] else None
        out.append({"_id": b["id"], "Código": b["codigo"], "Nombre": b["nombre"], "Estación": b["est"] or "",
                    "Capacidad kg": f"{b['capacidad_kg']:,}" if b["capacidad_kg"] else "",
                    "Última calibración": b["ultima_calibracion"] or "", "Próxima calibración": b["proxima_calibracion"] or "",
                    "Certificado": b["certificado"] or "", "Estado": ("Vigente" + (f" ({dias} días)" if dias is not None else "")) if vigente else "VENCIDA",
                    "Activa": "Sí" if b["activa"] else "No"})
    return out

@accion("basculas", "nueva", "Dar de alta una báscula", "maestros",
        [C("codigo", "Código (ej. BAS-POX-1)", req=True), C("nombre", "Nombre", req=True), C("estacion_id", "Estación", "entero", True, "estaciones"),
         C("capacidad_kg", "Capacidad máxima (kg)", "entero", True)])
def nueva(con, u, d):
    codigo = d["codigo"].strip().upper()
    if con.execute("SELECT 1 FROM bascula WHERE codigo=?", (codigo,)).fetchone():
        raise ReglaError("Ya existe una báscula con ese código.", 400)
    bid = insertar(con, "bascula", {"codigo": codigo, "nombre": d["nombre"], "estacion_id": d["estacion_id"], "capacidad_kg": d["capacidad_kg"], "activa": 1})
    return {"mensaje": f"Báscula {codigo} registrada (#{bid}). Registra su calibración para que sus pesajes sean válidos para cobro."}

@accion("basculas", "calibrar", "Registrar calibración", "maestros",
        [C("bascula_id", "Báscula", "entero", True, "basculas"), C("fecha", "Fecha de calibración", "fecha", True),
         C("proxima", "Próxima calibración", "fecha", True), C("certificado", "Certificado o dictamen", req=True)],
        "Captura los datos del certificado emitido por el laboratorio o la unidad de verificación autorizada.")
def calibrar(con, u, d):
    b = una(con, "SELECT * FROM bascula WHERE id=?", d["bascula_id"], error="Báscula inexistente.")
    if d["fecha"] > hoy():
        raise ReglaError("La fecha de calibración no puede ser futura.", 400)
    if d["proxima"] <= d["fecha"]:
        raise ReglaError("La próxima calibración debe ser posterior a la fecha de calibración.", 400)
    actualizar(con, "bascula", b["id"], {"ultima_calibracion": d["fecha"], "proxima_calibracion": d["proxima"], "certificado": d["certificado"]})
    return {"mensaje": f"Calibración de {b['codigo']} registrada: vigente hasta {d['proxima']}."}
