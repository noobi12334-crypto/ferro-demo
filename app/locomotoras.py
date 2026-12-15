"""Locomotoras como equipo, su asignación a trenes y los totales del tren (carros + locomotoras).

- Una locomotora solo puede estar en un tren activo (en formación o anticipado) y debe estar en servicio.
- Toneladas brutas = tara de cada carro + carga neta (peso de la guía o, si no hay, el último pesaje) + locomotoras.
  Si falta un dato, el total se marca como parcial y se dice qué falta: no se inventa.
- Los límites de longitud y tonelaje son parámetros opcionales (vacíos = no se revisan): cada ferrocarril fija los suyos.
"""
from .nucleo import C, ReglaError, accion, actualizar, ahora, filas, fuente, insertar, parametro, una, vista

ACTIVOS = ("en_formación", "anticipado")
ESTADOS = {"servicio": "En servicio", "taller": "En taller", "fuera_servicio": "Fuera de servicio"}
PAPELES = {"lider": "Líder (cabeza)", "auxiliar": "Auxiliar", "empuje": "Empuje (cola)"}

def _equipo(x):
    return f"{x['inicial']} {x['numero']}"

def tren_actual(con, loco_id):
    return con.execute(f"""SELECT t.* FROM tren_locomotora tl JOIN tren t ON t.id=tl.tren_id
                           WHERE tl.locomotora_id=? AND t.estado IN ({','.join('?' * len(ACTIVOS))})""", (loco_id, *ACTIVOS)).fetchone()

@fuente("locomotoras_libres")
def _libres(con):
    out = []
    for l in filas(con, "SELECT l.*, e.codigo est FROM locomotora l LEFT JOIN estacion e ON e.id=l.estacion_id WHERE l.estado='servicio' ORDER BY l.inicial, l.numero"):
        if not tren_actual(con, l["id"]):
            out.append((l["id"], f"{_equipo(l)} · {l['modelo'] or ''} · {l['potencia_hp'] or '?'} HP · {l['est'] or 'sin ubicación'}"))
    return out

@fuente("locomotoras")
def _todas(con):
    return [(l["id"], _equipo(l)) for l in filas(con, "SELECT * FROM locomotora ORDER BY inicial, numero")]

# ---------------------------------------------------------------- catálogo
@accion("trenes", "locomotora_alta", "Dar de alta una locomotora", "maestros",
        [C("inicial", "Iniciales (marca)", req=True), C("numero", "Número", req=True), C("modelo", "Modelo"),
         C("potencia_hp", "Potencia (HP)", "entero"), C("peso_kg", "Peso en orden de marcha (kg)", "entero"),
         C("longitud_m", "Longitud (m)", "numero"), C("estacion_id", "Estación donde está", "entero", opciones="estaciones")],
        "Toma los datos de la ficha técnica de la locomotora. Sin peso o longitud, los totales del tren saldrán parciales.")
def alta(con, u, d):
    inicial, numero = d["inicial"].strip().upper(), d["numero"].strip().upper()
    if not inicial.isalnum() or len(inicial) > 4 or not numero.isalnum() or len(numero) > 10:
        raise ReglaError("Las iniciales van de 1 a 4 letras y el número sin espacios.", 400)
    if con.execute("SELECT 1 FROM locomotora WHERE inicial=? AND numero=?", (inicial, numero)).fetchone():
        raise ReglaError(f"La locomotora {inicial} {numero} ya existe.")
    if con.execute("SELECT 1 FROM carro WHERE inicial=? AND numero=?", (inicial, numero)).fetchone():
        raise ReglaError(f"{inicial} {numero} ya está registrado como carro.")
    for campo, minimo, maximo, nombre in (("potencia_hp", 100, 10000, "potencia"), ("peso_kg", 10000, 400000, "peso"),
                                          ("longitud_m", 5, 45, "longitud")):
        v = d.get(campo)
        if v not in (None, "") and not minimo <= float(v) <= maximo:
            raise ReglaError(f"Revisa la {nombre}: {v} está fuera de lo esperado ({minimo} a {maximo}).", 400)
    insertar(con, "locomotora", {"inicial": inicial, "numero": numero, "modelo": d.get("modelo"), "potencia_hp": d.get("potencia_hp"),
                                 "peso_kg": d.get("peso_kg"), "longitud_m": d.get("longitud_m"), "estacion_id": d.get("estacion_id"),
                                 "estado": "servicio", "creada_en": ahora()})
    return {"mensaje": f"Locomotora {inicial} {numero} dada de alta en servicio."}

@accion("trenes", "locomotora_estado", "Cambiar estado de una locomotora", "maestros",
        [C("id", "Locomotora", "entero", True, opciones="locomotoras"), C("estado", "Estado", req=True, opciones=list(ESTADOS.items())),
         C("estacion_id", "Estación donde está", "entero", opciones="estaciones"), C("nota", "Motivo o nota")],
        "Una locomotora asignada a un tren activo no puede ir a taller: primero quítala del tren.")
def cambiar_estado(con, u, d):
    l = una(con, "SELECT * FROM locomotora WHERE id=?", d["id"], error="Locomotora inexistente.")
    t = tren_actual(con, l["id"])
    if d["estado"] != "servicio" and t:
        raise ReglaError(f"{_equipo(l)} está en el tren #{t['id']} {t['identificacion']}: quítala primero.")
    cambios = {"estado": d["estado"], "nota": d.get("nota") or l["nota"]}
    if d.get("estacion_id"):
        cambios["estacion_id"] = d["estacion_id"]
    actualizar(con, "locomotora", l["id"], cambios)
    return {"mensaje": f"{_equipo(l)}: {ESTADOS[d['estado']].lower()}."}

@vista("trenes", "locomotoras", "Locomotoras", filtros=[C("estado", "Estado", opciones=list(ESTADOS.items()))],
       fila=[("trenes.locomotora_estado", "Cambiar estado")])
def ver_locomotoras(con, f):
    sql, args = "SELECT l.*, e.codigo est FROM locomotora l LEFT JOIN estacion e ON e.id=l.estacion_id", []
    if f.get("estado"):
        sql += " WHERE l.estado=?"; args.append(f["estado"])
    out = []
    for l in filas(con, sql + " ORDER BY l.inicial, l.numero", *args):
        t = tren_actual(con, l["id"])
        out.append({"_id": l["id"], "_valores": {"estado": l["estado"], "estacion_id": l["estacion_id"]},
                    "Equipo": _equipo(l), "Modelo": l["modelo"] or "", "HP": l["potencia_hp"] or "",
                    "Peso (t)": round(l["peso_kg"] / 1000, 1) if l["peso_kg"] else "", "Longitud (m)": l["longitud_m"] or "",
                    "Estado": ESTADOS.get(l["estado"], l["estado"]), "Ubicación": l["est"] or "—",
                    "Tren": f"#{t['id']} {t['identificacion']}" if t else "", "Nota": l["nota"] or ""})
    return {"filas": out, "resumen": [("Locomotoras", len(out)), ("En servicio", sum(r["Estado"] == "En servicio" for r in out)),
                                      ("En trenes activos", sum(bool(r["Tren"]) for r in out)),
                                      ("En taller o fuera", sum(r["Estado"] != "En servicio" for r in out))]}

# ---------------------------------------------------------------- asignación
@accion("trenes", "asignar_locomotora", "Asignar locomotora al tren", "mover",
        [C("id", "Tren", "entero", True, valor="oculto"), C("locomotora_id", "Locomotora disponible", "entero", True, "locomotoras_libres"),
         C("papel", "Papel", req=True, opciones=list(PAPELES.items()), valor="lider")],
        "Solo aparecen las que están en servicio y no van en otro tren.", oculta=True)
def asignar(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["id"], error="Tren inexistente.")
    if t["estado"] not in ACTIVOS:
        raise ReglaError("Solo se asignan locomotoras a un tren en formación o anticipado.")
    l = una(con, "SELECT * FROM locomotora WHERE id=?", d["locomotora_id"], error="Locomotora inexistente.")
    if l["estado"] != "servicio":
        raise ReglaError(f"{_equipo(l)} no está en servicio ({ESTADOS.get(l['estado'], l['estado']).lower()}).")
    otro = tren_actual(con, l["id"])
    if otro:
        raise ReglaError(f"{_equipo(l)} ya va en el tren #{otro['id']} {otro['identificacion']}.")
    if t["direccion"] == "salida" and l["estacion_id"] and t["estacion_id"] and l["estacion_id"] != t["estacion_id"]:
        est = con.execute("SELECT codigo FROM estacion WHERE id=?", (l["estacion_id"],)).fetchone()
        raise ReglaError(f"{_equipo(l)} está en {est['codigo'] if est else 'otra estación'}, no donde se forma el tren.")
    if d["papel"] == "lider" and con.execute("SELECT 1 FROM tren_locomotora WHERE tren_id=? AND papel='lider'", (t["id"],)).fetchone():
        raise ReglaError("El tren ya tiene locomotora líder: asigna esta como auxiliar o de empuje.")
    sec = con.execute("SELECT COALESCE(MAX(secuencia),0)+1 FROM tren_locomotora WHERE tren_id=?", (t["id"],)).fetchone()[0]
    insertar(con, "tren_locomotora", {"tren_id": t["id"], "locomotora_id": l["id"], "secuencia": sec, "papel": d["papel"], "asignada_en": ahora()})
    tot = totales(con, t["id"])
    return {"mensaje": f"{_equipo(l)} asignada al tren #{t['id']} como {PAPELES[d['papel']].lower()}. " + texto_totales(tot)}

@accion("trenes", "quitar_locomotora", "Quitar locomotora del tren", "mover",
        [C("id", "Tren", "entero", True, valor="oculto"), C("locomotora_id", "Locomotora", "entero", True, valor="oculto")],
        "La locomotora queda libre para otro tren.", oculta=True)
def quitar(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["id"], error="Tren inexistente.")
    if t["estado"] not in ACTIVOS:
        raise ReglaError("El tren ya no está activo: su registro de locomotoras se conserva.")
    r = una(con, "SELECT * FROM tren_locomotora WHERE tren_id=? AND locomotora_id=?", t["id"], d["locomotora_id"],
            error="Esa locomotora no va en este tren.")
    con.execute("DELETE FROM tren_locomotora WHERE id=?", (r["id"],))
    return {"mensaje": "Locomotora quitada del tren."}

def de_tren(con, tren_id):
    return filas(con, """SELECT l.*, tl.papel, tl.secuencia FROM tren_locomotora tl JOIN locomotora l ON l.id=tl.locomotora_id
                         WHERE tl.tren_id=? ORDER BY tl.secuencia""", tren_id)

def al_cerrar_tren(con, t, estacion_id=None):
    """Al despachar un tren, sus locomotoras salen con él (sin ubicación); al recibirlo, quedan en la estación."""
    for l in de_tren(con, t["id"]):
        actualizar(con, "locomotora", l["id"], {"estacion_id": estacion_id,
                                                "nota": f"Salió con el tren #{t['id']} {t['identificacion']}" if estacion_id is None else l["nota"]})

# ---------------------------------------------------------------- totales
def peso_neto(con, x):
    """Carga neta del carro en kg y de dónde salió; None si no se sabe."""
    if not x["cargado"]:
        return 0, ""
    if x["guia_numero"]:
        g = con.execute("SELECT peso_kg FROM guia WHERE numero=? ORDER BY id DESC", (x["guia_numero"],)).fetchone()
        if g and g["peso_kg"]:
            return g["peso_kg"], "guía"
    p = con.execute("""SELECT p.neto_kg FROM pesaje p JOIN carro c ON c.id=p.carro_id WHERE c.inicial=? AND c.numero=?
                       ORDER BY p.id DESC""", (x["inicial"], x["numero"])).fetchone()
    if p:
        return p["neto_kg"], "báscula"
    return None, ""

def totales(con, tren_id):
    carros = filas(con, """SELECT x.*, c.tara_kg, c.longitud_m FROM tren_carro x
                           LEFT JOIN carro c ON c.inicial=x.inicial AND c.numero=x.numero WHERE x.tren_id=?""", tren_id)
    locos = de_tren(con, tren_id)
    sin_tara, sin_largo, sin_carga, locos_incompletas = [], [], [], []
    bruto = neto = largo = 0
    for x in carros:
        eq = _equipo(x)
        if x["tara_kg"]:
            bruto += x["tara_kg"]
        else:
            sin_tara.append(eq)
        if x["longitud_m"]:
            largo += x["longitud_m"]
        else:
            sin_largo.append(eq)
        n, _ = peso_neto(con, x)
        if n is None:
            sin_carga.append(eq)
        else:
            bruto += n; neto += n
    hp = 0
    for l in locos:
        hp += l["potencia_hp"] or 0
        if l["peso_kg"]:
            bruto += l["peso_kg"]
        if l["longitud_m"]:
            largo += l["longitud_m"]
        if not (l["peso_kg"] and l["longitud_m"] and l["potencia_hp"]):
            locos_incompletas.append(_equipo(l))
    faltan = []
    for lista, que in ((sin_tara, "sin tara"), (sin_largo, "sin longitud"), (sin_carga, "cargados sin peso de guía ni pesaje"),
                       (locos_incompletas, "locomotoras sin peso, longitud o potencia")):
        if lista:
            faltan.append(f"{len(lista)} {que}: {', '.join(lista[:5])}{'…' if len(lista) > 5 else ''}")
    t_bruto = round(bruto / 1000, 1)
    avisos = []
    if not locos:
        avisos.append("El tren no tiene locomotora asignada.")
    elif not any(l["papel"] == "lider" for l in locos):
        avisos.append("Ninguna locomotora está marcada como líder.")
    for clave, valor, nombre, unidad in (("tren_longitud_max_m", largo, "longitud", "m"), ("tren_toneladas_max", t_bruto, "tonelaje", "t")):
        limite = parametro(con, clave)
        try:
            if limite and valor > float(limite):
                avisos.append(f"La {nombre} ({valor:,.0f} {unidad}) pasa del límite configurado ({float(limite):,.0f} {unidad}).")
        except ValueError:
            pass
    return {"carros": len(carros), "cargados": sum(1 for x in carros if x["cargado"]), "vacios": sum(1 for x in carros if not x["cargado"]),
            "locomotoras": len(locos), "hp": hp, "longitud_m": round(largo, 1), "toneladas_brutas": t_bruto,
            "toneladas_netas": round(neto / 1000, 1), "hp_por_t": round(hp / t_bruto, 2) if hp and t_bruto else None,
            "parcial": bool(faltan), "faltan": faltan, "avisos": avisos,
            "lista_locomotoras": [{"id": l["id"], "equipo": _equipo(l), "modelo": l["modelo"] or "", "hp": l["potencia_hp"],
                                   "papel": PAPELES.get(l["papel"], l["papel"]), "peso_t": round(l["peso_kg"] / 1000, 1) if l["peso_kg"] else None,
                                   "longitud_m": l["longitud_m"]} for l in locos]}

def texto_totales(t):
    s = (f"{t['carros']} carros, {t['locomotoras']} locomotora{'s' if t['locomotoras'] != 1 else ''}: "
         f"{t['longitud_m']:,.1f} m y {t['toneladas_brutas']:,.1f} t brutas" + (f", {t['hp_por_t']} HP/t" if t["hp_por_t"] else "") + ".")
    if t["parcial"]:
        s += " Totales parciales (" + "; ".join(t["faltan"]) + ")."
    return s + ("" if not t["avisos"] else " " + " ".join(t["avisos"]))

@accion("trenes", "limites_tren", "Límites de longitud y tonelaje", "maestros",
        [C("longitud_max_m", "Longitud máxima del tren (m)", "numero"), C("toneladas_max", "Toneladas brutas máximas", "numero")],
        "Déjalos vacíos para no revisarlos. Usa los valores autorizados por tu ferrocarril para la ruta; el programa no trae valores propios.")
def limites(con, u, d):
    hechos = []
    for clave, campo, nombre in (("tren_longitud_max_m", "longitud_max_m", "longitud"), ("tren_toneladas_max", "toneladas_max", "tonelaje")):
        v = d.get(campo)
        if v in (None, ""):
            con.execute("DELETE FROM parametro WHERE clave=?", (clave,))
            hechos.append(f"{nombre}: sin revisar")
        else:
            if v <= 0:
                raise ReglaError(f"El límite de {nombre} debe ser mayor que cero.", 400)
            con.execute("INSERT INTO parametro(clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (clave, str(v)))
            hechos.append(f"{nombre}: {v:,.0f}")
    return {"mensaje": "Límites del tren guardados (" + "; ".join(hechos) + ")."}
