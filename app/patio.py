"""Patio, movimientos, retenciones, trenes e intercambio."""
import json
from datetime import datetime, timezone
from .nucleo import (C, ReglaError, accion, actualizar, ahora, exigir, filas, fuente, hoy, insertar, si, una, vista)
from . import modelos_carro, peligrosos, reglas

RETENCIONES_DE_SEGURIDAD = {"mal_orden", "peligroso", "peso", "embargo", "aduana"}

# ---------------------------------------------------------------- listas
@fuente("carros")
def _carros(con):
    return [(r["id"], f"{r['inicial']} {r['numero']} · {r['tipo']} · {r['via'] or 'sin vía'}") for r in con.execute(
        """SELECT c.*, v.codigo via FROM carro c LEFT JOIN via v ON v.id=c.via_id WHERE c.en_linea=1
           ORDER BY c.inicial, c.numero""")]

@fuente("vias")
def _vias(con):
    return [(r["id"], f"{r['est']} / {r['codigo']} · {r['nombre']}") for r in con.execute(
        "SELECT v.*, e.codigo est FROM via v JOIN estacion e ON e.id=v.estacion_id ORDER BY e.codigo, v.codigo")]

@fuente("estaciones")
def _estaciones(con):
    return [(r["id"], f"{r['codigo']} · {r['nombre']}") for r in con.execute("SELECT * FROM estacion ORDER BY codigo")]

@fuente("clientes")
def _clientes(con):
    return [(r["id"], f"{r['codigo']} · {r['nombre']}") for r in con.execute("SELECT * FROM cliente ORDER BY codigo")]

@fuente("ferrocarriles")
def _ferrocarriles(con):
    return [(r["scac"], f"{r['scac']} · {r['nombre']}") for r in con.execute("SELECT * FROM ferrocarril ORDER BY scac")]

@fuente("tipos_retencion")
def _tipos_ret(con):
    return [(r["codigo"], r["nombre"]) for r in con.execute("SELECT * FROM tipo_retencion ORDER BY nombre")]

# ---------------------------------------------------------------- utilidades de dominio
def carro_por_id(con, cid):
    return una(con, "SELECT * FROM carro WHERE id=?", cid, error="Carro inexistente.")

def buscar_carro(con, inicial, numero):
    return con.execute("""SELECT * FROM carro WHERE inicial=? AND CAST(numero AS INTEGER)=CAST(? AS INTEGER)""",
                       ((inicial or "").upper(), numero)).fetchone()

def retenciones_activas(con, carro_id, solo_que_impiden=False):
    sql = """SELECT r.*, t.nombre, t.impide_salida FROM retencion r LEFT JOIN tipo_retencion t ON t.codigo=r.tipo
             WHERE r.carro_id=? AND r.liberada_en IS NULL"""
    if solo_que_impiden:
        sql += " AND COALESCE(t.impide_salida,1)=1"
    return filas(con, sql, carro_id)

def retener(con, tipo, carro_id=None, unidad_id=None, motivo=""):
    ya = con.execute("""SELECT 1 FROM retencion WHERE tipo=? AND liberada_en IS NULL AND COALESCE(carro_id,0)=?
                        AND COALESCE(unidad_id,0)=?""", (tipo, carro_id or 0, unidad_id or 0)).fetchone()
    if not ya:
        insertar(con, "retencion", {"tipo": tipo, "carro_id": carro_id, "unidad_id": unidad_id, "motivo": motivo, "creada_en": ahora()})

def liberar_automaticas(con, tipo, carro_id=None, unidad_id=None, quien="sistema"):
    con.execute("""UPDATE retencion SET liberada_en=?, liberada_por=?, nota='Condición corregida'
        WHERE tipo=? AND liberada_en IS NULL AND COALESCE(carro_id,0)=? AND COALESCE(unidad_id,0)=?""",
        (ahora(), quien, tipo, carro_id or 0, unidad_id or 0))

def cabe(con, carro, via):
    ocupado = con.execute("SELECT COALESCE(SUM(longitud_m),0) t FROM carro WHERE via_id=? AND id<>?",
                          (via["id"], carro["id"])).fetchone()["t"]
    libre = via["longitud_m"] - ocupado
    if carro["longitud_m"] > libre + 1e-9:
        raise ReglaError(f"No cabe: la vía {via['codigo']} tiene {libre:.1f} m libres y el carro mide {carro['longitud_m']:.1f} m.")

def siguiente_posicion(con, via_id):
    return con.execute("SELECT COALESCE(MAX(posicion),0)+1 p FROM carro WHERE via_id=?", (via_id,)).fetchone()["p"]

def evento(con, usuario, carro_id, tipo, origen=None, destino=None, **extra):
    """Registra un hecho confirmado en el historial del equipo."""
    fecha = extra.pop("fecha", None) or ahora()
    return insertar(con, "movimiento", {"carro_id": carro_id, "tipo": tipo, "origen_id": origen, "destino_id": destino,
        "estado": "confirmado", "fecha_evento": fecha, "creado_por": usuario["nombre"], "creado_en": ahora(),
        "confirmado_por": usuario["nombre"], "confirmado_en": ahora(), **extra})

def avisos_de(con, carro):
    a = []
    if carro["mal_orden"]: a.append("el carro está en mal orden")
    if carro["restriccion"]: a.append("restricción: " + carro["restriccion"])
    if carro["inspeccion_pendiente"]: a.append("inspección pendiente")
    a += ["retención: " + (r["nombre"] or r["tipo"]) for r in retenciones_activas(con, carro["id"])]
    return (" Avisos: " + "; ".join(a) + ".") if a else ""

def fecha_evento(d):
    if not d.get("fecha"):
        return ahora()
    if d["fecha"] > hoy():
        raise ReglaError("La fecha del hecho no puede ser futura.", 400)
    return d["fecha"] + "T12:00:00+00:00"

# ---------------------------------------------------------------- patio (gráfico) e inventario
def _estadia_horas(llegada):
    if not llegada:
        return None
    try:
        d = datetime.fromisoformat(llegada if "T" in llegada else llegada + "T00:00:00+00:00")
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - d).total_seconds() / 3600)
    except ValueError:
        return None

def patio_grafico(con, estacion=None):
    est = filas(con, "SELECT id,codigo,nombre FROM estacion ORDER BY id")
    estacion = estacion or (est[0]["id"] if est else 0)
    vias = filas(con, "SELECT * FROM via WHERE estacion_id=? ORDER BY id", estacion)
    for v in vias:
        v["carros"] = filas(con, "SELECT * FROM carro WHERE via_id=? AND en_linea=1 ORDER BY posicion", v["id"])
        for c in v["carros"]:
            c["retenido"] = [r["nombre"] or r["tipo"] for r in retenciones_activas(con, c["id"])]
            c["no_sale"] = motivos_fuera(con, c)
            g = guia_activa(con, c)
            pel = peligrosos.peligro_de(con, g["stcc"]) if g and c["cargado"] else None
            c["peligro"] = peligrosos.etiqueta(pel)
            c["peligro_clase"] = (pel["clase"] or "") if pel else ""
            c["destino"] = c["block_to"] or (g["dest_cod"] if g else "") or ""
            c["guia_numero"] = g["numero"] if g else ""
            c["consignatario"] = (g["cons"] or "") if g else ""
            c["mercancia"] = (g["merc_desc"] or g["stcc"] or "") if g else ""
            carga_kg = (g["peso_kg"] or 0) if (g and c["cargado"]) else 0
            c["peso_bruto_t"] = round(((c["tara_kg"] or 0) + carga_kg) / 1000, 1)
            h = _estadia_horas(c["llegada"])
            c["estadia_horas"] = round(h, 1) if h is not None else None
            c["estadia_dias"] = round(h / 24, 1) if h is not None else None
            mov = con.execute("SELECT estado FROM movimiento WHERE carro_id=? AND estado IN ('programado','simulado') ORDER BY id DESC LIMIT 1",
                              (c["id"],)).fetchone()
            c["mov_pendiente"] = mov["estado"] if mov else ""
        v["ocupado_m"] = round(sum(c["longitud_m"] for c in v["carros"]), 1)
        v["disponible_m"] = round(v["longitud_m"] - v["ocupado_m"], 1)
        v["peso_bruto_t"] = round(sum(c["peso_bruto_t"] for c in v["carros"]), 1)
    return {"estaciones": est, "estacion": estacion, "vias": vias}

INVENTARIO = """SELECT c.*, v.codigo via, e.codigo est, v.tipo tipo_via FROM carro c
                LEFT JOIN via v ON v.id=c.via_id LEFT JOIN estacion e ON e.id=v.estacion_id WHERE c.en_linea=1"""

def fila_carro(con, c):
    ret = ", ".join(r["nombre"] or r["tipo"] for r in retenciones_activas(con, c["id"]))
    return {"_id": c["id"], "Equipo": f"{c['inicial']} {c['numero']}", "Tipo": c["tipo"], "AAR": c["tipo_aar"] or "",
            "Estación": c["est"] or "", "Vía": c["via"] or "", "Pos.": c["posicion"], "L/V": "Cargado" if c["cargado"] else "Vacío",
            "Entregar a": c["block_to"] or "", "Dejar en": c["switch_to"] or "", "Mal orden": si(c["mal_orden"]),
            "Retenciones": ret}

@vista("patio", "inventario", "Inventario en línea",
       filtros=[C("estacion", "Estación", "entero", opciones="estaciones"), C("estado", "Carga", opciones=[("1", "Cargado"), ("0", "Vacío")])],
       fila=[("patio.mal_orden", "Mal orden"), ("patio.mo_liberar", "Liberar MO", {"Mal orden": "Sí"}),
             ("patio.cargar", "Cargar", {"L/V": "Vacío"}), ("patio.descargar", "Descargar", {"L/V": "Cargado"}),
             ("patio.liberacion", "Liberar carro"), ("patio.inspeccionado", "Inspeccionado")])
def inventario(con, f):
    sql, args = INVENTARIO, []
    if f.get("estacion"):
        sql += " AND e.id=?"; args.append(f["estacion"])
    if f.get("estado") is not None:
        sql += " AND c.cargado=?"; args.append(f["estado"])
    out = [fila_carro(con, c) for c in con.execute(sql + " ORDER BY e.codigo, v.codigo, c.posicion", args)]
    return {"filas": out, "resumen": [("Carros", len(out)), ("Cargados", sum(r["L/V"] == "Cargado" for r in out)),
            ("Vacíos", sum(r["L/V"] == "Vacío" for r in out)), ("Mal orden", sum(r["Mal orden"] == "Sí" for r in out)),
            ("Con retención", sum(bool(r["Retenciones"]) for r in out))]}

@vista("patio", "movimientos", "Movimientos", filtros=[C("equipo", "Equipo (inicial y número)")],
       fila=[("patio.confirmar", "Confirmar", {"Estado": "programado"}), ("patio.cancelar", "Cancelar", {"Estado": "programado"}),
             ("patio.cancelar", "Cancelar", {"Estado": "simulado"})],
       nota="Simulado y programado no cambian el inventario. Solo la confirmación del personal autorizado lo cambia.")
def movimientos(con, f):
    sql = """SELECT m.*, c.inicial, c.numero, o.codigo o, d.codigo d FROM movimiento m JOIN carro c ON c.id=m.carro_id
             LEFT JOIN via o ON o.id=m.origen_id LEFT JOIN via d ON d.id=m.destino_id"""
    args = []
    if f.get("equipo"):
        sql += " WHERE REPLACE(c.inicial||c.numero,' ','')=?"; args.append(f["equipo"].upper().replace(" ", ""))
    return [{"_id": m["id"], "#": m["id"], "Equipo": f"{m['inicial']} {m['numero']}", "Hecho": m["tipo"], "De": m["o"] or "",
             "A": m["d"] or m["ferrocarril"] or "", "Estado": m["estado"], "Fecha del hecho": m["fecha_evento"][:16].replace("T", " "),
             "Registró": m["creado_por"], "Confirmó": m["confirmado_por"] or "", "Nota": m["nota"] or ""}
            for m in con.execute(sql + " ORDER BY m.id DESC LIMIT 500", args)]

def _mover(con, u, d, estado):
    carro = carro_por_id(con, d["carro_id"])
    via = una(con, "SELECT * FROM via WHERE id=?", d["destino_id"], error="Vía inexistente.")
    if not carro["en_linea"]:
        raise ReglaError("El carro ya no está en línea.")
    if carro["via_id"] == via["id"]:
        raise ReglaError("El carro ya está registrado en esa vía.")
    if estado == "programado" and con.execute("SELECT 1 FROM movimiento WHERE carro_id=? AND estado='programado'", (carro["id"],)).fetchone():
        raise ReglaError("El carro ya tiene un movimiento programado; confírmalo o cancélalo.")
    cabe(con, carro, via)
    tipo = "colocacion" if via["tipo"] == "cliente" else "traslado"
    mid = insertar(con, "movimiento", {"carro_id": carro["id"], "tipo": tipo, "origen_id": carro["via_id"], "destino_id": via["id"],
        "estado": estado, "cliente_id": via["cliente_id"], "fecha_evento": ahora(), "creado_por": u["nombre"], "creado_en": ahora()})
    return {"mensaje": f"Movimiento {estado} #{mid} registrado. El inventario no cambia hasta confirmar." + avisos_de(con, carro)}

CAMPOS_MOVER = [C("carro_id", "Carro", "entero", True, "carros"), C("destino_id", "Vía destino", "entero", True, "vias")]

@accion("patio", "simular", "Simular movimiento", "mover", CAMPOS_MOVER)
def simular(con, u, d):
    return _mover(con, u, d, "simulado")

@accion("patio", "programar", "Programar movimiento", "mover", CAMPOS_MOVER)
def programar(con, u, d):
    return _mover(con, u, d, "programado")

@accion("patio", "mover_ahora", "Mover y confirmar ahora", "confirmar", CAMPOS_MOVER,
        "Registra el movimiento ya hecho en campo: el inventario cambia en este momento.")
def mover_ahora(con, u, d):
    _mover(con, u, d, "programado")
    mid = con.execute("SELECT id FROM movimiento WHERE carro_id=? AND estado='programado' ORDER BY id DESC", (d["carro_id"],)).fetchone()["id"]
    r = confirmar(con, u, {"id": mid, "fecha": None})
    return {"mensaje": f"Movimiento #{mid} registrado y confirmado: el carro ya está en la nueva vía." + r["mensaje"].removeprefix("Movimiento confirmado.")}

ID = [C("id", "Registro", "entero", True, valor="oculto")]

@accion("patio", "confirmar", "Confirmar movimiento realizado", "confirmar", ID + [C("fecha", "Fecha en que se hizo (vacío = ahora)", "fecha")],
        nota="Confirma solo lo que el personal verificó en campo.", oculta=True)
def confirmar(con, u, d):
    m = una(con, "SELECT * FROM movimiento WHERE id=?", d["id"], error="Movimiento inexistente.")
    if m["estado"] != "programado":
        raise ReglaError("Solo un movimiento programado puede confirmarse.")
    carro = carro_por_id(con, m["carro_id"])
    via = una(con, "SELECT * FROM via WHERE id=?", m["destino_id"])
    if carro["via_id"] != m["origen_id"]:
        raise ReglaError("El carro ya no está en la vía de origen; reprograma el movimiento.")
    cabe(con, carro, via)
    actualizar(con, "carro", carro["id"], {"via_id": via["id"], "posicion": siguiente_posicion(con, via["id"])})
    actualizar(con, "movimiento", m["id"], {"estado": "confirmado", "confirmado_por": u["nombre"], "confirmado_en": ahora(),
                                            "fecha_evento": fecha_evento(d)})
    hechos = reglas.aplicar(con, u, "movimiento", carro["id"])
    origen_est = con.execute("SELECT estacion_id FROM via WHERE id=?", (m["origen_id"],)).fetchone()
    if origen_est and origen_est["estacion_id"] != via["estacion_id"]:
        hechos += reglas.aplicar(con, u, "estacion", carro["id"])
    return {"mensaje": "Movimiento confirmado." + (" Reglas aplicadas: " + "; ".join(hechos) if hechos else "")}

@accion("patio", "cancelar", "Cancelar movimiento", "mover", ID, oculta=True)
def cancelar(con, u, d):
    m = una(con, "SELECT * FROM movimiento WHERE id=?", d["id"], error="Movimiento inexistente.")
    if m["estado"] not in ("simulado", "programado"):
        raise ReglaError("Solo se cancelan movimientos simulados o programados.")
    actualizar(con, "movimiento", m["id"], {"estado": "cancelado"})

@accion("patio", "mal_orden", "Marcar mal orden", "mover", ID + [C("motivo", "Defecto observado", req=True)], oculta=True)
def mal_orden(con, u, d):
    c = carro_por_id(con, d["id"])
    actualizar(con, "carro", c["id"], {"mal_orden": 1})
    retener(con, "mal_orden", c["id"], motivo=d["motivo"])
    evento(con, u, c["id"], "mal_orden", c["via_id"], c["via_id"], nota=d["motivo"])

@accion("patio", "mo_liberar", "Liberar de mal orden", "confirmar", ID + [C("nota", "Reparación / quién autorizó", req=True)], oculta=True)
def mo_liberar(con, u, d):
    c = carro_por_id(con, d["id"])
    if not c["mal_orden"]:
        raise ReglaError("El carro no está en mal orden.")
    actualizar(con, "carro", c["id"], {"mal_orden": 0})
    liberar_automaticas(con, "mal_orden", c["id"], quien=u["nombre"])
    evento(con, u, c["id"], "mo_liberado", c["via_id"], c["via_id"], nota=d["nota"])

@accion("patio", "inspeccionado", "Registrar inspección", "confirmar", ID + [C("nota", "Resultado y responsable", req=True)], oculta=True)
def inspeccionado(con, u, d):
    c = carro_por_id(con, d["id"])
    actualizar(con, "carro", c["id"], {"inspeccion_pendiente": 0})
    evento(con, u, c["id"], "inspeccion", c["via_id"], c["via_id"], nota=d["nota"])

def _carga(con, u, d, cargar):
    c = carro_por_id(con, d["id"])
    if bool(c["cargado"]) == cargar:
        raise ReglaError("El carro ya está " + ("cargado." if cargar else "vacío."))
    via = una(con, "SELECT * FROM via WHERE id=?", c["via_id"] or 0, error="El carro no está en una vía.")
    if via["tipo"] not in ("cliente", "carga", "rampa"):
        raise ReglaError("Para cargar o descargar, el carro debe estar colocado en una vía de cliente, carga o rampa.")
    actualizar(con, "carro", c["id"], {"cargado": int(cargar)})
    evento(con, u, c["id"], "carga" if cargar else "descarga", via["id"], via["id"], cliente_id=via["cliente_id"], fecha=fecha_evento(d))
    if not cargar:
        con.execute("UPDATE guia SET estado='cerrada' WHERE inicial=? AND numero_carro=? AND estado='activa'", (c["inicial"], c["numero"]))

FECHA = C("fecha", "Fecha del hecho (vacío = hoy)", "fecha")

@accion("patio", "cargar", "Registrar carga", "mover", ID + [FECHA], oculta=True)
def cargar(con, u, d):
    _carga(con, u, d, True)

@accion("patio", "descargar", "Registrar descarga", "mover", ID + [FECHA], oculta=True)
def descargar(con, u, d):
    _carga(con, u, d, False)

@accion("patio", "liberacion", "Liberación por el cliente", "mover", ID + [FECHA], "Detiene el conteo de demora.", oculta=True)
def liberacion(con, u, d):
    c = carro_por_id(con, d["id"])
    via = con.execute("SELECT * FROM via WHERE id=?", (c["via_id"] or 0,)).fetchone()
    if not via or via["tipo"] != "cliente":
        raise ReglaError("Solo se liberan carros colocados en una vía de cliente.")
    fe = fecha_evento(d)
    col = con.execute("SELECT fecha_evento FROM movimiento WHERE carro_id=? AND tipo='colocacion' AND estado='confirmado' ORDER BY id DESC LIMIT 1", (c["id"],)).fetchone()
    if col and fe[:10] < col["fecha_evento"][:10]:
        raise ReglaError("La liberación no puede ser anterior a la colocación.")
    evento(con, u, c["id"], "liberacion", via["id"], via["id"], cliente_id=via["cliente_id"], fecha=fe)

@accion("patio", "alta_carro", "Dar de alta un carro", "maestros",
        [C("inicial", "Inicial", req=True), C("numero", "Número", req=True),
         C("modelo_id", "Modelo (llena tipo, medidas, tara y capacidad)", "entero", opciones="modelos_carro"),
         C("tipo", "Tipo", opciones=[("furgon", "Furgón"), ("gondola", "Góndola"), ("tolva", "Tolva"), ("tanque", "Carrotanque"), ("plataforma", "Plataforma")]),
         C("tipo_aar", "Tipo AAR"), C("longitud_m", "Longitud (m)", "numero"), C("tara_kg", "Tara (kg)", "entero"),
         C("capacidad_kg", "Capacidad (kg)", "entero"), C("via_id", "Vía", "entero", True, "vias")],
        "Elige el modelo y se llenan los datos de referencia; corrige con la placa del carro lo que no coincida.")
def alta_carro(con, u, d):
    from .modelos_carro import completar_alta
    d["inicial"] = d["inicial"].upper()
    validar_marca(d["inicial"], d["numero"])
    if buscar_carro(con, d["inicial"], d["numero"]):
        raise ReglaError("Ese carro ya existe.")
    del_modelo = completar_alta(con, d)
    via = una(con, "SELECT * FROM via WHERE id=?", d["via_id"], error="Vía inexistente.")
    cabe(con, {"id": 0, "longitud_m": d["longitud_m"]}, via)
    cid = insertar(con, "carro", {**{k: v for k, v in d.items() if v not in (None, "")}, "posicion": siguiente_posicion(con, via["id"]), "llegada": ahora()})
    evento(con, u, cid, "alta", None, via["id"])
    nombres = {"tipo": "tipo", "tipo_aar": "AAR", "longitud_m": "longitud", "tara_kg": "tara", "capacidad_kg": "capacidad"}
    return {"mensaje": f"Carro {d['inicial']} {d['numero']} dado de alta en la vía {via['codigo']}." +
            (f" Del modelo se tomó: {', '.join(nombres[x] for x in del_modelo)} (dato de referencia; verifica la placa)." if del_modelo
             else " Con modelo asignado: si usaste sus datos de referencia, confírmalos con la placa." if d.get("modelo_id") else "")}

def validar_marca(inicial, numero):
    if not (1 <= len(inicial) <= 4 and inicial.isalpha()):
        raise ReglaError("La inicial del equipo lleva de 1 a 4 letras.", 400)
    if not (str(numero).isdigit() and 1 <= len(str(numero)) <= 10):
        raise ReglaError("El número del equipo lleva de 1 a 10 dígitos.", 400)

# ---------------------------------------------------------------- retenciones
@vista("retenciones", "activas", "Colas de retención activas", filtros=[C("tipo", "Cola", opciones="tipos_retencion")],
       fila=[("retenciones.liberar", "Liberar")])
def activas(con, f):
    sql = """SELECT r.*, t.nombre, t.impide_salida, c.inicial, c.numero, u.inicial ui, u.numero un, v.codigo via FROM retencion r
        LEFT JOIN tipo_retencion t ON t.codigo=r.tipo LEFT JOIN carro c ON c.id=r.carro_id LEFT JOIN via v ON v.id=c.via_id
        LEFT JOIN unidad u ON u.id=r.unidad_id WHERE r.liberada_en IS NULL"""
    args = []
    if f.get("tipo"):
        sql += " AND r.tipo=?"; args.append(f["tipo"])
    out = [{"_id": r["id"], "_es_unidad": not r["inicial"], "Cola": r["nombre"] or r["tipo"],
            "Equipo": f"{r['inicial']} {r['numero']}" if r["inicial"] else f"{r['ui']} {r['un']}", "Vía": r["via"] or "",
            "Motivo": r["motivo"], "Impide salida": si(r["impide_salida"]), "Desde": r["creada_en"][:16].replace("T", " ")}
           for r in con.execute(sql + " ORDER BY r.id", args)]
    cuenta = {}
    for r in out:
        cuenta[r["Cola"]] = cuenta.get(r["Cola"], 0) + 1
    return {"filas": out, "resumen": list(cuenta.items())}

@vista("retenciones", "historial", "Liberadas")
def liberadas(con, f):
    return [{"Cola": r["tipo"], "Equipo": f"{r['inicial'] or ''} {r['numero'] or ''}", "Motivo": r["motivo"],
             "Liberada": (r["liberada_en"] or "")[:16].replace("T", " "), "Por": r["liberada_por"], "Nota": r["nota"] or ""}
            for r in con.execute("""SELECT r.*, c.inicial, c.numero FROM retencion r LEFT JOIN carro c ON c.id=r.carro_id
                                    WHERE r.liberada_en IS NOT NULL ORDER BY r.liberada_en DESC LIMIT 300""")]

@accion("retenciones", "colocar", "Colocar retención", "liberar",
        [C("carro_id", "Carro", "entero", True, "carros"), C("tipo", "Cola", req=True, opciones="tipos_retencion"), C("motivo", "Motivo", req=True)])
def colocar(con, u, d):
    carro_por_id(con, d["carro_id"])
    una(con, "SELECT 1 FROM tipo_retencion WHERE codigo=?", d["tipo"], error="Cola inexistente.")
    retener(con, d["tipo"], d["carro_id"], motivo=d["motivo"])

@accion("retenciones", "liberar", "Liberar retención", "liberar", ID + [C("nota", "Justificación", req=True)], oculta=True)
def liberar(con, u, d):
    r = una(con, "SELECT * FROM retencion WHERE id=?", d["id"], error="Retención inexistente.")
    if r["liberada_en"]:
        raise ReglaError("La retención ya estaba liberada.")
    if r["tipo"] in RETENCIONES_DE_SEGURIDAD:
        exigir(u, "confirmar")
    if r["tipo"] == "mal_orden" and r["carro_id"] and carro_por_id(con, r["carro_id"])["mal_orden"]:
        raise ReglaError("Primero libera el mal orden desde el inventario.")
    actualizar(con, "retencion", r["id"], {"liberada_en": ahora(), "liberada_por": u["nombre"], "nota": d["nota"]})

# ---------------------------------------------------------------- trenes e intercambio
@fuente("trenes_entrada")
def _te(con):
    return [(r["id"], f"#{r['id']} {r['identificacion']} ({r['ferrocarril'] or ''})") for r in
            con.execute("SELECT * FROM tren WHERE direccion='entrada' AND estado='anticipado'")]

@vista("trenes", "trenes", "Trenes y consists",
       fila=[("trenes.recibir", "Recibir", {"Estado": "anticipado"}), ("trenes.despachar", "Entregar / despachar", {"Estado": "en formación"}),
             ("trenes.asignar_locomotora", "Locomotora", {"Estado": "en formación"}), ("trenes.asignar_locomotora", "Locomotora", {"Estado": "anticipado"}),
             ("trenes.itinerario", "Recorrido", {"Estado": "en formación"}), ("trenes.itinerario", "Recorrido", {"Estado": "anticipado"}),
             ("trenes.paso", "Paso por estación", {"Estado": "en formación"}), ("trenes.paso", "Paso por estación", {"Estado": "anticipado"}),
             ("edi.generar_418", "Generar 418", {"Sentido": "salida"}), ("trenes.anular", "Anular", {"Estado": "en formación"}),
             ("trenes.anular", "Anular", {"Estado": "anticipado"})])
def trenes(con, f):
    from .locomotoras import totales
    out = []
    for t in con.execute("""SELECT t.*, e.codigo est FROM tren t LEFT JOIN estacion e ON e.id=t.estacion_id ORDER BY t.id DESC LIMIT 300"""):
        tot = totales(con, t["id"])
        out.append({"_id": t["id"], "#": t["id"], "Identificación": t["identificacion"], "Sentido": t["direccion"], "Ferrocarril": t["ferrocarril"] or "",
                    "Estación": t["est"] or "", "Estado": t["estado"].replace("_", " "), "Carros": tot["carros"],
                    "Locomotoras": ", ".join(l["equipo"] for l in tot["lista_locomotoras"]) or "—",
                    "Metros": f"{tot['longitud_m']:,.0f}" + ("*" if tot["parcial"] else ""),
                    "Toneladas": f"{tot['toneladas_brutas']:,.0f}" + ("*" if tot["parcial"] else ""), "ETA": t["eta"] or ""})
    return out

@vista("trenes", "composicion", "Composición", filtros=[C("tren", "Número de tren (#)", "entero")],
       nota="Con un número de tren se ven sus locomotoras y los totales. * = total parcial porque falta algún dato.")
def composicion(con, f):
    from .locomotoras import totales, texto_totales
    sql = "SELECT x.*, t.identificacion FROM tren_carro x JOIN tren t ON t.id=x.tren_id"
    args = []
    if f.get("tren"):
        sql += " WHERE t.id=?"; args.append(f["tren"])
    out = []
    if f.get("tren"):
        t = con.execute("SELECT * FROM tren WHERE id=?", (f["tren"],)).fetchone()
        tot = totales(con, f["tren"]) if t else None
        if tot:
            out += [{"Tren": f"#{t['id']} {t['identificacion']}", "Sec.": f"L{i}", "Equipo": l["equipo"], "AAR": "Locomotora",
                     "L/V": l["papel"], "STCC": "", "Peligro": "", "Guía": "", "Consignatario": f"{l['modelo']} · {l['hp'] or '?'} HP"}
                    for i, l in enumerate(tot["lista_locomotoras"], 1)]
    out += [{"Tren": f"#{r['tren_id']} {r['identificacion']}", "Sec.": r["secuencia"], "Equipo": f"{r['inicial']} {r['numero']}",
             "AAR": r["tipo_aar"] or "", "L/V": "Cargado" if r["cargado"] else "Vacío", "STCC": r["stcc"] or "",
             "Peligro": peligrosos.etiqueta(peligrosos.peligro_de(con, r["stcc"])) if r["cargado"] else "",
             "Guía": r["guia_numero"] or "", "Consignatario": r["consignatario"] or ""}
            for r in con.execute(sql + " ORDER BY x.tren_id DESC, x.secuencia", args)]
    if not f.get("tren") or not tot:
        return out
    p = "*" if tot["parcial"] else ""
    return {"filas": out, "resumen": [("Carros", f"{tot['carros']} ({tot['cargados']} cargados)"), ("Locomotoras", tot["locomotoras"]),
                                      ("Longitud", f"{tot['longitud_m']:,.0f} m{p}"), ("Toneladas brutas", f"{tot['toneladas_brutas']:,.0f} t{p}"),
                                      ("HP por tonelada", tot["hp_por_t"] or "—")],
            "aviso": texto_totales(tot)}

peligrosos.registrar_hoja()

@accion("trenes", "formar", "Formar tren de salida desde una vía", "mover",
        [C("identificacion", "Identificación del tren", req=True), C("ferrocarril", "Entrega a", req=True, opciones="ferrocarriles"),
         C("via_id", "Vía de la que se arma", "entero", True, "vias")],
        "Los carros con mal orden o retención que impide salida se dejan fuera y se informan.")
def formar(con, u, d):
    via = una(con, "SELECT * FROM via WHERE id=?", d["via_id"], error="Vía inexistente.")
    carros = filas(con, "SELECT * FROM carro WHERE via_id=? AND en_linea=1 ORDER BY posicion", via["id"])
    buenos, fuera = [], []
    for c in carros:
        motivos = motivos_fuera(con, c)
        (fuera.append(f"{c['inicial']} {c['numero']} ({', '.join(motivos)})") if motivos else buenos.append(c))
    if not buenos:
        raise ReglaError("Ningún carro de esa vía puede salir. " + "; ".join(fuera))
    tid, revision = crear_tren(con, d, via["estacion_id"], buenos)
    return {"mensaje": f"Tren #{tid} formado con {len(buenos)} carros." + (" Fuera: " + "; ".join(fuera) if fuera else "") + revision}

def guia_activa(con, c):
    return con.execute("""SELECT g.*, cl.nombre cons, rem.nombre rem, o.codigo orig_cod, d.codigo dest_cod, m.descripcion merc_desc
        FROM guia g LEFT JOIN cliente cl ON cl.id=g.consignatario_id LEFT JOIN cliente rem ON rem.id=g.remitente_id
        LEFT JOIN estacion o ON o.id=g.origen_id LEFT JOIN estacion d ON d.id=g.destino_id
        LEFT JOIN mercancia m ON m.stcc=g.stcc
        WHERE g.inicial=? AND g.numero_carro=? AND g.estado IN ('activa','emitida') ORDER BY g.id DESC""", (c["inicial"], c["numero"])).fetchone()

def motivos_fuera(con, c):
    """Por qué un carro no puede ir en un tren de salida (lista vacía = sí puede)."""
    motivos = [r["nombre"] or r["tipo"] for r in retenciones_activas(con, c["id"], True)]
    if c["mal_orden"] and "Mal orden" not in motivos:
        motivos.append("Mal orden")
    if con.execute("""SELECT 1 FROM tren_carro x JOIN tren t ON t.id=x.tren_id WHERE t.estado='en_formación'
                      AND x.inicial=? AND x.numero=?""", (c["inicial"], c["numero"])).fetchone():
        motivos.append("ya está en otro tren")
    return motivos

def crear_tren(con, d, estacion_id, carros):
    tid = insertar(con, "tren", {"identificacion": d["identificacion"], "direccion": "salida", "ferrocarril": d["ferrocarril"],
                                 "estacion_id": estacion_id, "estado": "en_formación", "creado_en": ahora()})
    for i, c in enumerate(carros, 1):
        g = guia_activa(con, c)
        insertar(con, "tren_carro", {"tren_id": tid, "secuencia": i, "inicial": c["inicial"], "numero": c["numero"], "tipo_aar": c["tipo_aar"],
            "cargado": c["cargado"], "stcc": g["stcc"] if g else None, "guia_numero": g["numero"] if g else None,
            "consignatario": g["cons"] if g else None})
    return tid, peligrosos.texto_revision(*peligrosos.revisar_tren(con, tid))

@accion("trenes", "armar", "Armar tren con iconos", "mover",
        [C("identificacion", "Identificación del tren", req=True), C("ferrocarril", "Entrega a", req=True, opciones="ferrocarriles"),
         C("carros", "Carros en orden", "area", True)],
        "Los carros van en el orden de la lista, del primero (junto a la locomotora) al último.")
def armar(con, u, d):
    try:
        ids = json.loads(d["carros"])
        assert isinstance(ids, list) and all(isinstance(x, int) for x in ids)
    except (ValueError, AssertionError):
        raise ReglaError("La lista de carros llegó dañada. Vuelve a armar el tren.", 400)
    if not ids:
        raise ReglaError("Agrega al menos un carro al tren.", 400)
    if len(ids) > 200 or len(set(ids)) != len(ids):
        raise ReglaError("La lista tiene carros repetidos o demasiados carros.", 400)
    carros, problemas, estaciones = [], [], set()
    for i in ids:
        c = carro_por_id(con, i)
        if not c["en_linea"] or not c["via_id"]:
            problemas.append(f"{c['inicial']} {c['numero']} (ya no está en línea)"); continue
        estaciones.add(con.execute("SELECT estacion_id FROM via WHERE id=?", (c["via_id"],)).fetchone()["estacion_id"])
        motivos = motivos_fuera(con, c)
        if motivos:
            problemas.append(f"{c['inicial']} {c['numero']} ({', '.join(motivos)})")
        carros.append(c)
    if problemas:
        raise ReglaError("Quita estos carros del tren: " + "; ".join(problemas))
    if len(estaciones) != 1:
        raise ReglaError("Todos los carros del tren deben estar en la misma estación.")
    tid, revision = crear_tren(con, d, estaciones.pop(), carros)
    return {"tren": tid, "mensaje": f"Tren #{tid} «{d['identificacion']}» formado con {len(carros)} carros, en el orden que armaste." + revision}

@accion("trenes", "despachar", "Confirmar entrega en intercambio", "confirmar", ID + [FECHA],
        "Registra que los carros salieron de la línea. No autoriza circulación: eso corresponde a despacho.", oculta=True)
def despachar(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["id"], error="Tren inexistente.")
    if t["direccion"] != "salida" or t["estado"] != "en_formación":
        raise ReglaError("Solo se despacha un tren de salida en formación.")
    malos, _ = peligrosos.revisar_tren(con, t["id"])
    if malos:
        raise ReglaError("Materiales peligrosos que no deben ir juntos: " + "; ".join(malos)
                         + ". Anula el tren, pon un carro sin peligrosos entre ellos y vuelve a formarlo.")
    fe = fecha_evento(d)
    for x in filas(con, "SELECT * FROM tren_carro WHERE tren_id=?", t["id"]):
        c = buscar_carro(con, x["inicial"], x["numero"])
        if not c or not c["en_linea"]:
            raise ReglaError(f"{x['inicial']} {x['numero']} ya no está en línea; anula y vuelve a formar el tren.")
        imp = retenciones_activas(con, c["id"], True)
        if c["mal_orden"] or imp:
            raise ReglaError(f"{x['inicial']} {x['numero']} tiene mal orden o retención; anula y vuelve a formar el tren.")
        evento(con, u, c["id"], "intercambio_salida", c["via_id"], None, ferrocarril=t["ferrocarril"], fecha=fe)
        actualizar(con, "carro", c["id"], {"en_linea": 0, "via_id": None, "posicion": None})
        con.execute("UPDATE guia SET estado='entregada' WHERE inicial=? AND numero_carro=? AND estado IN ('activa','emitida')",
                    (c["inicial"], c["numero"]))
    actualizar(con, "tren", t["id"], {"estado": "despachado", "despachado_en": ahora()})
    from .locomotoras import al_cerrar_tren
    al_cerrar_tren(con, t)

@accion("trenes", "recibir", "Recibir intercambio de entrada", "confirmar",
        ID + [C("via_id", "Vía de recibo", "entero", True, "vias"),
              C("longitud_m", "Longitud (m) para carros que aún no están en el catálogo", "numero"), FECHA], oculta=True)
def recibir_tren(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["id"], error="Tren inexistente.")
    if t["direccion"] != "entrada" or t["estado"] != "anticipado":
        raise ReglaError("Solo se recibe un consist anticipado de entrada.")
    via = una(con, "SELECT * FROM via WHERE id=?", d["via_id"], error="Vía inexistente.")
    fe, hechos, total = fecha_evento(d), [], 0
    for x in filas(con, "SELECT * FROM tren_carro WHERE tren_id=? ORDER BY secuencia", t["id"]):
        c = buscar_carro(con, x["inicial"], x["numero"])
        if c and c["en_linea"]:
            raise ReglaError(f"{x['inicial']} {x['numero']} ya está en línea. Corrige el consist o el inventario antes de recibir.")
        if not c:
            if not d["longitud_m"]:
                raise ReglaError(f"{x['inicial']} {x['numero']} es nuevo: indica la longitud de los carros nuevos.")
            cid = insertar(con, "carro", {"inicial": x["inicial"], "numero": x["numero"], "tipo": x["tipo_aar"] or "sin clasificar",
                                          "tipo_aar": x["tipo_aar"], "longitud_m": d["longitud_m"], "en_linea": 0})
            c = carro_por_id(con, cid)
        cabe(con, c, via)
        actualizar(con, "carro", c["id"], {"en_linea": 1, "via_id": via["id"], "posicion": siguiente_posicion(con, via["id"]),
            "cargado": x["cargado"], "llegada": fe, "block_to": None, "switch_to": None})
        evento(con, u, c["id"], "intercambio_entrada", None, via["id"], ferrocarril=t["ferrocarril"], fecha=fe)
        total += 1
        g = con.execute("""SELECT * FROM guia WHERE inicial=? AND numero_carro=? AND estado IN ('recibida_edi','activa','emitida')
                           ORDER BY id DESC""", (c["inicial"], c["numero"])).fetchone()
        if g and g["estado"] == "recibida_edi":
            from .comercial import activar_recibida
            hechos += [f"{c['inicial']} {c['numero']}: {a}" for a in activar_recibida(con, u, g["id"])]
        elif g:
            from .comercial import retenciones_por_guia
            actualizar(con, "guia", g["id"], {"estado": "activa"})
            actualizar(con, "carro", c["id"], {"block_to": g["block_to"], "switch_to": g["switch_to"]})
            retenciones_por_guia(con, u, g, carro_por_id(con, c["id"]))
        elif x["cargado"]:
            retener(con, "sin_guia", c["id"], motivo="Recibido cargado y sin guía")
        hechos += reglas.aplicar(con, u, "intercambio", c["id"])
    actualizar(con, "tren", t["id"], {"estado": "recibido", "recibido_en": ahora()})
    from .locomotoras import al_cerrar_tren
    al_cerrar_tren(con, t, via["estacion_id"])
    return {"mensaje": f"Carros recibidos en {via['codigo']}: {total}." + (" Reglas: " + "; ".join(hechos) if hechos else "")}

@accion("trenes", "anular", "Anular tren", "mover", ID + [C("motivo", "Motivo", req=True)], oculta=True)
def anular(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["id"], error="Tren inexistente.")
    if t["estado"] not in ("en_formación", "anticipado"):
        raise ReglaError("Ese tren ya no puede anularse.")
    actualizar(con, "tren", t["id"], {"estado": "anulado"})

# ---------------------------------------------------------------- drill-down (drawer) y búsqueda global (command palette)
def detalle_carro(con, ident):
    """Ficha completa de un carro (por id o inicial+número) para el panel lateral."""
    from . import historial
    if str(ident).isdigit():
        c = carro_por_id(con, int(ident))
    else:
        ini, num = historial._separar(ident)
        c = buscar_carro(con, ini, num) if ini else None
        if not c:
            raise ReglaError("Carro inexistente.", 404)
    via = con.execute("""SELECT v.id, v.codigo, v.nombre, v.tipo, e.id est_id, e.codigo est, e.nombre est_nombre
                         FROM via v JOIN estacion e ON e.id=v.estacion_id WHERE v.id=?""", (c["via_id"] or 0,)).fetchone()
    g = guia_activa(con, c)
    pel = peligrosos.peligro_de(con, g["stcc"]) if g and c["cargado"] else None
    carga_kg = (g["peso_kg"] or 0) if (g and c["cargado"]) else 0
    h = _estadia_horas(c["llegada"]) if c["en_linea"] else None
    mov = con.execute("SELECT id, estado, tipo FROM movimiento WHERE carro_id=? AND estado IN ('programado','simulado') ORDER BY id DESC LIMIT 1",
                      (c["id"],)).fetchone()
    rets = [{"id": r["id"], "tipo": r["tipo"], "nombre": r["nombre"] or r["tipo"], "motivo": r["motivo"],
             "desde": (r["creada_en"] or "")[:16].replace("T", " "), "impide_salida": bool(r["impide_salida"])}
            for r in retenciones_activas(con, c["id"])]
    insps = []
    for i in filas(con, """SELECT i.*, (SELECT GROUP_CONCAT(id) FROM inspeccion_foto WHERE inspeccion_id=i.id) fotos
                           FROM inspeccion i WHERE i.carro_id=? ORDER BY i.id DESC LIMIT 5""", c["id"]):
        insps.append({"id": i["id"], "fecha": (i["creada_en"] or "")[:16].replace("T", " "), "tipo": i["tipo"],
                      "resultado": i["resultado"], "nota": i["nota"] or "", "por": i["creada_por"],
                      "fotos": [int(x) for x in (i["fotos"] or "").split(",") if x]})
    return {
        "carro": {
            "id": c["id"], "inicial": c["inicial"], "numero": c["numero"], "tipo": c["tipo"], "tipo_aar": c["tipo_aar"] or "",
            "longitud_m": c["longitud_m"], "tara_kg": c["tara_kg"], "capacidad_kg": c["capacidad_kg"],
            "documentacion": modelos_carro.documentacion(con, c),
            "cargado": bool(c["cargado"]), "mal_orden": bool(c["mal_orden"]), "restriccion": c["restriccion"] or "",
            "inspeccion_pendiente": bool(c["inspeccion_pendiente"]), "en_linea": bool(c["en_linea"]),
            "via_id": c["via_id"], "via": via["codigo"] if via else "", "via_nombre": via["nombre"] if via else "",
            "via_tipo": via["tipo"] if via else "", "estacion_id": via["est_id"] if via else None,
            "estacion": via["est"] if via else "", "estacion_nombre": via["est_nombre"] if via else "",
            "posicion": c["posicion"], "block_to": c["block_to"] or "", "switch_to": c["switch_to"] or "",
            "llegada": (c["llegada"] or "")[:16].replace("T", " "),
            "estadia_horas": round(h, 1) if h is not None else None,
            "estadia_dias": round(h / 24, 1) if h is not None else None,
            "peso_bruto_t": round(((c["tara_kg"] or 0) + carga_kg) / 1000, 1),
            "no_sale": motivos_fuera(con, c),
            "mov_pendiente": dict(mov) if mov else None,
        },
        "guia": {
            "id": g["id"], "numero": g["numero"], "estado": g["estado"], "fecha": g["fecha"],
            "origen": g["orig_cod"] or "", "destino": g["dest_cod"] or "", "remitente": g["rem"] or "",
            "consignatario": g["cons"] or "", "stcc": g["stcc"] or "", "mercancia": g["merc_desc"] or "",
            "peso_kg": g["peso_kg"], "pago": g["pago"] or "", "ruta": g["ruta"] or "", "sello": g["sello"] or "",
            "referencia": g["referencia"] or "",
            "peligro": {"etiqueta": peligrosos.etiqueta(pel), "onu": pel["onu"], "clase": pel["clase"], "gre": pel["gre"]} if pel else None,
        } if g else None,
        "retenciones": rets,
        "inspecciones": insps,
        "historial": [{"fecha": historial._fecha(x["fecha"]), "que": x["que"], "donde": x["donde"],
                       "detalle": x["detalle"], "quien": x["quien"], "tipo": x["tipo"]}
                      for x in historial.linea_de_tiempo(con, c)[:15]],
    }

def detalle_tren(con, tren_id):
    """Ficha de un tren y su consist ordenado para el panel lateral."""
    t = una(con, """SELECT t.*, e.codigo est, e.nombre est_nombre FROM tren t LEFT JOIN estacion e ON e.id=t.estacion_id WHERE t.id=?""",
            tren_id, error="Tren inexistente.")
    carros = []
    for x in filas(con, "SELECT * FROM tren_carro WHERE tren_id=? ORDER BY secuencia", t["id"]):
        c = buscar_carro(con, x["inicial"], x["numero"])
        pel = peligrosos.peligro_de(con, x["stcc"]) if x["cargado"] else None
        carros.append({"secuencia": x["secuencia"], "carro_id": c["id"] if c else None,
                       "inicial": x["inicial"], "numero": x["numero"], "tipo_aar": x["tipo_aar"] or "",
                       "cargado": bool(x["cargado"]), "stcc": x["stcc"] or "", "guia_numero": x["guia_numero"] or "",
                       "consignatario": x["consignatario"] or "", "peligro": peligrosos.etiqueta(pel)})
    malos, avisos = peligrosos.revisar_tren(con, t["id"])
    from .locomotoras import totales
    return {"totales": totales(con, t["id"]), "tren": {"id": t["id"], "identificacion": t["identificacion"], "direccion": t["direccion"],
                     "ferrocarril": t["ferrocarril"] or "", "estado": t["estado"], "estacion": t["est"] or "",
                     "estacion_nombre": t["est_nombre"] or "", "eta": t["eta"] or "", "creado_en": (t["creado_en"] or "")[:16].replace("T", " ")},
            "carros": carros, "incompatibles": malos, "avisos": avisos}

def buscar_global(con, texto):
    """Búsqueda rápida de carros, estaciones y trenes para la paleta de comandos."""
    q = (texto or "").strip()
    if not q:
        return {"carros": [], "estaciones": [], "trenes": []}
    like = "%" + q.upper().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    plano = "%" + q.upper().replace(" ", "").replace("-", "").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    carros = filas(con, """SELECT c.id, c.inicial, c.numero, c.tipo, c.cargado, c.mal_orden, c.en_linea,
                                  v.codigo via, e.codigo est,
                                  (SELECT COUNT(*) FROM retencion r WHERE r.carro_id=c.id AND r.liberada_en IS NULL) ret_n
                           FROM carro c LEFT JOIN via v ON v.id=c.via_id LEFT JOIN estacion e ON e.id=v.estacion_id
                           WHERE UPPER(c.inicial||c.numero) LIKE ? ESCAPE '\\' OR UPPER(c.inicial||' '||c.numero) LIKE ? ESCAPE '\\'
                           ORDER BY c.en_linea DESC, c.inicial, c.numero LIMIT 8""", plano, like)
    estaciones = filas(con, """SELECT id, codigo, nombre, tipo FROM estacion
                               WHERE UPPER(codigo) LIKE ? ESCAPE '\\' OR UPPER(nombre) LIKE ? ESCAPE '\\'
                               ORDER BY id LIMIT 6""", like, like)
    trenes = filas(con, """SELECT t.id, t.identificacion, t.direccion, t.estado, t.ferrocarril,
                                  (SELECT COUNT(*) FROM tren_carro x WHERE x.tren_id=t.id) n
                           FROM tren t
                           WHERE UPPER(t.identificacion) LIKE ? ESCAPE '\\' OR CAST(t.id AS TEXT)=?
                                 OR UPPER(COALESCE(t.ferrocarril,'')) LIKE ? ESCAPE '\\'
                           ORDER BY t.id DESC LIMIT 6""", like, q.lstrip("#"), like)
    return {"carros": carros, "estaciones": estaciones, "trenes": trenes}
