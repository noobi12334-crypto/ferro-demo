"""Motor X12.

1) Sobre (ISA/GS/ST/SE/GE/IEA), duplicados y acuse 997.
2) Reglas tomadas de las guías de implementación de CN, versión 8030, para 417 y 418.
   «error» = la guía lo declara o lo limita expresamente; «aviso» = diferencia con su ejemplo.
3) Procesamiento: 418 crea un consist anticipado, 417 crea una guía de llegada, 997 actualiza lo enviado.
4) Flujo separado en tres planos: técnico (recibido / generado), funcional (validación y acuse 997) y operativo
   (conciliación física). Un saliente se autoriza antes de marcarse enviado; un 997 nunca concilia por sí solo.
5) El mensaje original nunca se modifica: una corrección es un mensaje nuevo ligado al original.

No transmite nada: los mensajes salientes quedan como archivo para enviarse por el canal autorizado.
"""
import json
from datetime import datetime, timezone
from .nucleo import (C, ReglaError, accion, actualizar, ahora, filas, insertar, parametro, transaccion, una, vista, hoy)
from . import reglas, edi_lectura
from .patio import buscar_carro

NOMBRES = {"404": "Información de embarque", "410": "Facturación", "417": "Guía ferroviaria entre transportistas",
    "418": "Consist anticipado de intercambio", "419": "Solicitud de loteo", "420": "Instrucciones de loteo",
    "422": "Pedido de equipo", "423": "Lista de maniobras industriales", "424": "Datos de equipo", "425": "Solicitud de guía",
    "426": "Guía de ingresos interlineal", "322": "Actividad de terminal e intercambio", "214": "Estado del transporte", "460": "Distribución de precios", "824": "Aviso de aplicación", "997": "Acuse funcional"}

def hallazgo(codigo, mensaje, sugerencia, segmento=None, nivel="error"):
    return {"codigo": codigo, "mensaje": mensaje, "sugerencia": sugerencia, "segmento": segmento, "nivel": nivel}

# ---------------------------------------------------------------- lectura y sobre
def separar(texto):
    t = texto.lstrip("﻿ \r\n\t")
    if not t.startswith("ISA") or len(t) < 20:
        raise ReglaError("El mensaje no inicia con un segmento ISA.", 400)
    sep = t[3]
    partes = t.split(sep, 16)
    if len(partes) < 17 or len(partes[16]) < 2:
        raise ReglaError("El segmento ISA está incompleto (requiere 16 elementos).", 400)
    fin = partes[16][1]
    return [s.strip("\r\n ").split(sep) for s in t.split(fin) if s.strip()]

def _el(seg, i):
    return seg[i].strip() if i < len(seg) else ""

def _num(v):
    return int(v) if v.isdigit() else None

def sobre_de(texto):
    segs = separar(texto)
    errores, grupos, transacciones = [], [], []
    isa = segs[0]
    info = {"emisor": _el(isa, 6), "receptor": _el(isa, 8), "control": _el(isa, 13), "uso": _el(isa, 15)}
    grupo = tx = iea = None
    for n, s in enumerate(segs[1:], start=2):
        tag = s[0].strip()
        if iea:
            errores.append(hallazgo("SOBRE", "Hay segmentos después de IEA.", "Envía un intercambio por mensaje.", n)); break
        if tag == "GS":
            if grupo:
                errores.append(hallazgo("SOBRE", "Inicia un grupo sin cerrar el anterior.", "Agrega el segmento GE.", n))
            grupo = {"funcional": _el(s, 1), "control": _el(s, 6), "version": _el(s, 8), "transacciones": [], "errores": []}
            grupos.append(grupo)
        elif tag == "ST":
            if not grupo or tx:
                errores.append(hallazgo("SOBRE", "Segmento ST fuera de lugar.", "Revisa el orden GS, ST, SE.", n)); continue
            tx = {"tipo": _el(s, 1), "nombre": NOMBRES.get(_el(s, 1), "Tipo no catalogado"), "control": _el(s, 2),
                  "grupo": grupo["control"], "version": grupo["version"], "segmentos": [s], "inicio": n, "errores": []}
            grupo["transacciones"].append(tx); transacciones.append(tx)
        elif tag == "SE":
            if not tx:
                errores.append(hallazgo("SOBRE", "SE sin un ST previo.", "Elimina el SE sobrante.", n)); continue
            tx["segmentos"].append(s)
            real = len(tx["segmentos"])
            if _num(_el(s, 1)) != real:
                tx["errores"].append(hallazgo("SE01", f"SE declara {_el(s, 1) or 'vacío'} segmentos y la transacción tiene {real}.",
                                              f"Cambia SE01 a {real} después de verificar que no falten datos.", n))
            if _el(s, 2) != tx["control"]:
                tx["errores"].append(hallazgo("SE02", "El control de SE no coincide con ST.", f"SE02 debe ser {tx['control']}.", n))
            tx = None
        elif tag == "GE":
            if tx:
                tx["errores"].append(hallazgo("SE", "Falta el cierre SE.", "Agrega SE antes de GE.", n)); tx = None
            if not grupo:
                errores.append(hallazgo("SOBRE", "GE sin un GS previo.", "Elimina el GE sobrante.", n)); continue
            if _num(_el(s, 1)) != len(grupo["transacciones"]):
                grupo["errores"].append(hallazgo("GE01", "El conteo de transacciones en GE no coincide.", f"GE01 debe ser {len(grupo['transacciones'])}.", n))
            if _el(s, 2) != grupo["control"]:
                grupo["errores"].append(hallazgo("GE02", "El control de GE no coincide con GS.", f"GE02 debe ser {grupo['control']}.", n))
            grupo = None
        elif tag == "IEA":
            iea = s
            if _num(_el(s, 1)) != len(grupos):
                errores.append(hallazgo("IEA01", "El conteo de grupos en IEA no coincide.", f"IEA01 debe ser {len(grupos)}.", n))
            if _el(s, 2) != info["control"]:
                errores.append(hallazgo("IEA02", "El control de IEA no coincide con ISA.", f"IEA02 debe ser {info['control']}.", n))
        elif tx:
            tx["segmentos"].append(s)
        else:
            errores.append(hallazgo("SOBRE", f"El segmento {tag} está fuera de una transacción.", "Debe ir entre ST y SE.", n))
    if tx: tx["errores"].append(hallazgo("SE", "Falta el cierre SE.", "Agrega el segmento SE."))
    if grupo: grupo["errores"].append(hallazgo("GE", "Falta el cierre GE.", "Agrega el segmento GE."))
    if not iea: errores.append(hallazgo("IEA", "Falta el cierre IEA.", "El archivo puede estar truncado; solicita reenvío."))
    if not transacciones: errores.append(hallazgo("VACIO", "El intercambio no contiene transacciones.", "Verifica el archivo."))
    info.update(errores=errores, grupos=grupos, transacciones=transacciones)
    return info

# ---------------------------------------------------------------- reglas de las guías 417 y 418
def _largo(t, seg, n, i, minimo, maximo, nombre, obligatorio=False):
    v = _el(seg, i)
    ref = f"{seg[0]}{i:02d}"
    if not v:
        if obligatorio:
            t["errores"].append(hallazgo(ref, f"{ref} ({nombre}) está vacío.", "Completa el dato con la fuente del embarque.", n))
    elif not minimo <= len(v) <= maximo:
        t["errores"].append(hallazgo(ref, f"{ref} ({nombre}) tiene {len(v)} caracteres; la guía pide de {minimo} a {maximo}.", "Corrige la longitud.", n))

def _fecha(t, seg, n, i, nombre, obligatorio=False):
    v = _el(seg, i)
    ref = f"{seg[0]}{i:02d}"
    if not v:
        if obligatorio:
            t["errores"].append(hallazgo(ref, f"Falta la fecha {ref} ({nombre}).", "Formato AAAAMMDD.", n))
        return
    try:
        if len(v) != 8:
            raise ValueError
        datetime.strptime(v, "%Y%m%d")
    except ValueError:
        t["errores"].append(hallazgo(ref, f"{ref} ({nombre}) no es una fecha válida: {v}.", "Formato AAAAMMDD.", n))

def _falta(t, tag, nivel="aviso"):
    t["errores"].append(hallazgo("GUIA", f"No viene el segmento {tag}.", "Revisa la guía de implementación.", None, nivel))

def validar_417(t):
    segs = list(enumerate(t["segmentos"], t["inicio"]))
    tags = [s[0] for _, s in segs]
    for tag in ("BX", "N7", "F9", "D9", "R2", "L5"):
        if tag not in tags:
            _falta(t, tag)
    if not any(s[0] == "N9" and _el(s, 1) == "BM" for _, s in segs):
        t["errores"].append(hallazgo("N9", "Falta un N9 con el número de carta de porte (N9*BM).", "La guía exige al menos uno."))
    partes, actual, primer_l5 = {}, None, True
    for n, s in segs:
        tag = s[0]
        if tag == "BX":
            _largo(t, s, n, 4, 1, 30, "identificación del embarque"); _largo(t, s, n, 5, 2, 4, "SCAC")
        elif tag == "N9" and _el(s, 1) == "BM":
            _largo(t, s, n, 2, 1, 15, "número de carta de porte", True); _fecha(t, s, n, 4, "fecha de la carta de porte", True)
        elif tag == "N7":
            _largo(t, s, n, 1, 1, 4, "inicial", True); _largo(t, s, n, 2, 1, 15, "número", True)
            _largo(t, s, n, 5, 3, 8, "tara"); _largo(t, s, n, 11, 2, 2, "RR"); _largo(t, s, n, 15, 4, 5, "longitud")
            _largo(t, s, n, 24, 1, 4, "tipo de carro AAR")
            if not _el(s, 24) and _el(s, 25):
                t["errores"].append(hallazgo("N724", "El tipo de carro AAR parece estar en N725.",
                    "Revisa el número de separadores; el ejemplo inicial de la guía trae uno de más.", n, "aviso"))
        elif tag == "M7":
            _largo(t, s, n, 1, 1, 15, "sello", True)
        elif tag == "N8":
            _largo(t, s, n, 1, 1, 6, "número de guía", True); _fecha(t, s, n, 2, "fecha de guía", True)
        elif tag in ("F9", "D9"):
            if len(_el(s, 1)) == 6:      # la tabla de la guía dice 1/5 y su propio ejemplo usa 6
                t["errores"].append(hallazgo(f"{tag}01", f"{tag}01 (FSAC) trae 6 caracteres: la tabla de la guía pide de 1 a 5, pero su ejemplo usa 6.",
                                             "Confirma la longitud con el socio antes de enviar.", n, "aviso"))
            else:
                _largo(t, s, n, 1, 1, 5, "FSAC")
            _largo(t, s, n, 2, 2, 30, "estación", True); _largo(t, s, n, 3, 2, 2, "estado")
            _largo(t, s, n, 8, 6, 9, "SPLC"); _largo(t, s, n, 9, 3, 15, "código postal")
        elif tag == "N1":
            actual = _el(s, 1); partes[actual] = {"n3": False, "n4": False, "seg": n}
            _largo(t, s, n, 2, 1, 35, "nombre de la parte", True)
            if _el(s, 3) == "C5" and len(_el(s, 4)) != 13:
                t["errores"].append(hallazgo("N104", "El CIF debe venir completo, con 13 caracteres.", "Incluye los ceros a la izquierda.", n))
        elif tag == "N3" and actual:
            partes[actual]["n3"] = True; _largo(t, s, n, 1, 1, 30, "dirección", True)
        elif tag == "N4" and actual:
            partes[actual]["n4"] = True; _largo(t, s, n, 1, 2, 30, "ciudad", True); _largo(t, s, n, 2, 2, 2, "estado", True)
        elif tag == "L5" and primer_l5:
            primer_l5 = False
            if not (len(_el(s, 3)) == 7 and _el(s, 3).isdigit()):
                t["errores"].append(hallazgo("L503", "El primer L5 debe traer el STCC de 7 dígitos.", "Verifica el código de mercancía.", n))
    if "CN" not in partes:
        t["errores"].append(hallazgo("N1", "Falta el consignatario (N1*CN).", "La guía exige N1, N3 y N4 del consignatario."))
    for rol, p in partes.items():
        for k, tag in (("n3", "N3"), ("n4", "N4")):
            if not p[k]:
                t["errores"].append(hallazgo(tag, f"La parte {rol} no trae {tag}.", "La guía exige N1, N3 y N4.", p["seg"]))

def validar_418(t):
    segs = list(enumerate(t["segmentos"], t["inicio"]))
    tags = [s[0] for _, s in segs]
    for tag in ("BAX", "W1", "W2"):
        if tag not in tags:
            _falta(t, tag, "error" if tag == "W2" else "aviso")
    vistos, detalle, n_carro, estado, otros = set(), {}, None, "", set()
    def cerrar():
        if n_carro and estado != "E":        # un vacío sin flete no tiene guía que describir
            for tag in ("W3", "W4", "W5"):
                if tag not in detalle:
                    t["errores"].append(hallazgo("GUIA", f"El carro del segmento {n_carro} no trae {tag}.", "El ejemplo de la guía incluye W3, W4 y W5 por carro.", n_carro, "aviso"))
    for n, s in segs:
        tag = s[0]
        if tag == "BAX":
            _largo(t, s, n, 1, 6, 9, "SPLC"); _fecha(t, s, n, 4, "fecha"); _largo(t, s, n, 6, 1, 10, "identificación del tren"); _largo(t, s, n, 7, 6, 9, "SPLC")
        elif tag == "W1":
            _largo(t, s, n, 1, 1, 12, "bloque")
        elif tag == "W2":
            cerrar(); detalle, n_carro, estado = {}, n, _el(s, 5)
            if estado and estado != "W":
                otros.add(estado)
            _largo(t, s, n, 1, 1, 4, "inicial", True); _largo(t, s, n, 2, 1, 15, "número", True)
            _largo(t, s, n, 3, 1, 30, "mercancía"); _largo(t, s, n, 6, 1, 3, "toneladas netas")
            _largo(t, s, n, 14, 1, 3, "posición"); _largo(t, s, n, 15, 1, 4, "tipo de carro AAR")
            eq = (_el(s, 1), _el(s, 2))
            if eq in vistos:
                t["errores"].append(hallazgo("W2", f"El equipo {eq[0]} {eq[1]} viene repetido.", "Cada carro va una vez por consist.", n))
            vistos.add(eq)
        elif tag in ("W3", "W4", "W5"):
            detalle[tag] = s
            if tag == "W3":
                _largo(t, s, n, 1, 1, 6, "número de guía"); _fecha(t, s, n, 2, "fecha de guía")
    cerrar()
    if otros:
        t["errores"].append(hallazgo("W205", f"Estado de equipo {', '.join(sorted(otros))}: la guía solo documenta W (vacío con flete).",
                                     "Confirma con el socio los códigos para cargado y vacío.", None, "aviso"))

VALIDADORES = {"417": validar_417, "418": validar_418}

def analizar(texto):
    a = sobre_de(texto)
    for t in a["transacciones"]:
        if t["tipo"] in VALIDADORES:
            if t["version"].startswith("00803"):
                VALIDADORES[t["tipo"]](t)
            else:
                t["errores"].append(hallazgo("VERSION", f"Versión {t['version'] or 'no indicada'}: solo hay guía para la 8030; no se revisó el contenido.",
                                             "Confirma la versión con el socio.", None, "aviso"))
        elif t["tipo"] != "997":
            t["errores"].append(hallazgo("GUIA", f"No hay guía de implementación cargada para el {t['tipo']}: solo se revisó la estructura del sobre.",
                                         "Pide al socio su guía de implementación para validar el contenido.", None, "aviso"))
        t["equipos"] = [{"inicial": _el(s, 1), "numero": _el(s, 2)} for s in t["segmentos"] if s[0] in ("N7", "W2")]
    return a

OPERATIVOS = {"417", "418"}             # tipos que describen equipo físico: quedan por conciliar
def _operativo(tipos):
    return "pendiente_conciliacion" if set(tipos) & OPERATIVOS else "no_aplica"

def todos(a):
    return a["errores"] + [e for g in a["grupos"] for e in g["errores"]] + [e for t in a["transacciones"] for e in t["errores"]]

def graves(a):
    return sum(e["nivel"] == "error" for e in todos(a))

# ---------------------------------------------------------------- generación
def _limpio(v, maximo=None):
    v = "".join(ch for ch in str(v if v is not None else "").upper() if ch not in "*~>^:\r\n" and ord(ch) < 127 or ch in "ÁÉÍÓÚÑÜ")
    v = v.translate(str.maketrans("ÁÉÍÓÚÑÜ", "AEIOUNU")).strip()
    return v[:maximo] if maximo else v

def seg(tag, **elementos):
    """seg("N7", e1="CN", e24="C214") -> lista con los huecos necesarios."""
    pos = {int(k[1:]): _limpio(v) for k, v in elementos.items() if v not in (None, "")}
    return [tag] + [pos.get(i, "") for i in range(1, max(pos, default=0) + 1)]

def sobre(emisor, receptor, control, funcional, transacciones, version="008030"):
    """transacciones: lista de (tipo, [segmentos]). Siempre se marca como PRUEBA (ISA15 = T)."""
    for v in (emisor, receptor):
        if not v or len(v) > 15 or any(c in v for c in "*~>^\r\n"):
            raise ReglaError("Identificador de socio inválido.", 400)
    f = datetime.now(timezone.utc)
    out = [["ISA", "00", " " * 10, "00", " " * 10, "ZZ", emisor.ljust(15), "ZZ", receptor.ljust(15),
            f.strftime("%y%m%d"), f.strftime("%H%M"), "^" if version == "008030" else "U",
            "00803" if version == "008030" else "00401", f"{control:09d}", "0", "T", ">"],
           ["GS", funcional, emisor, receptor, f.strftime("%Y%m%d"), f.strftime("%H%M"), str(control), "X", version]]
    for i, (tipo, cuerpo) in enumerate(transacciones, 1):
        st = f"{control % 100000:05d}{i:04d}"
        out += [["ST", tipo, st], *cuerpo, ["SE", str(len(cuerpo) + 2), st]]
    out += [["GE", str(len(transacciones)), str(control)], ["IEA", "1", f"{control:09d}"]]
    return "~\n".join("*".join(s) for s in out) + "~\n"

def siguiente_control(con):
    return con.execute("SELECT COALESCE(MAX(id),0)+1001 n FROM mensaje_edi").fetchone()["n"]

def generar_997(a, control):
    txs = []
    for g in a["grupos"]:
        if g["funcional"] == "FA":      # un acuse no se acusa
            continue
        cuerpo, ok_n = [["AK1", g["funcional"], g["control"]]], 0
        mal = bool(a["errores"] or g["errores"])
        for t in g["transacciones"]:
            ok = not mal and not any(e["nivel"] == "error" for e in t["errores"])
            ok_n += ok
            cuerpo += [["AK2", t["tipo"], t["control"]], ["AK5", "A" if ok else "R"]]
        total = len(g["transacciones"])
        cuerpo.append(["AK9", "A" if total and ok_n == total else ("P" if ok_n else "R"), str(total), str(total), str(ok_n)])
        txs.append(("997", cuerpo))
    return sobre(a["receptor"], a["emisor"], control, "FA", txs, a["grupos"][0]["version"] or "008030") if txs else None

def guardar_saliente(con, u, receptor, tipo, funcional, cuerpo):
    emisor = parametro(con, "ferrocarril_scac")
    control = siguiente_control(con)
    texto = sobre(emisor, receptor, control, funcional, [(tipo, cuerpo)])
    a = analizar(texto)
    mid = insertar(con, "mensaje_edi", {"direccion": "saliente", "emisor": emisor, "receptor": receptor, "control": f"{control:09d}",
        "grupo": str(control), "tipos": tipo, "estado": "con_errores" if graves(a) else "pendiente_autorizacion", "original": texto,
        "resultado": json.dumps(a, ensure_ascii=False), "usuario": u["nombre"], "fecha": ahora(), "operativo": _operativo([tipo])})
    n = len(todos(a))
    return {"mensaje": f"Mensaje EDI #{mid} ({tipo}) generado para {receptor} y NO transmitido." +
            (f" Tiene {n} observaciones contra la guía: revísalas en el Centro EDI." if n else " Queda pendiente de autorización."), "ir": mid}

ID = [C("id", "Registro", "entero", True, valor="oculto")]

@accion("edi", "generar_418", "Generar consist anticipado 418", "edi", ID, "Se genera como prueba (ISA15 = T).", oculta=True)
def generar_418(con, u, d):
    t = una(con, "SELECT * FROM tren WHERE id=?", d["id"], error="Tren inexistente.")
    if t["direccion"] != "salida":
        raise ReglaError("El 418 se genera para un tren de salida.")
    est = una(con, "SELECT * FROM estacion WHERE id=?", t["estacion_id"])
    f = datetime.now(timezone.utc)
    propio = parametro(con, "ferrocarril_scac")
    cuerpo = [seg("BAX", e1=est["splc"], e2="T", e3="139", e4=f.strftime("%Y%m%d"), e5=f.strftime("%H%M"),
                  e6=_limpio(t["identificacion"], 10), e7=est["splc"]),
              seg("W1", e1="CUT")]
    for x in filas(con, "SELECT * FROM tren_carro WHERE tren_id=? ORDER BY secuencia", t["id"]):
        g = con.execute("""SELECT g.*, co.nombre cn, co.ciudad cci, co.estado ces, re.nombre rn, o.fsac, o.nombre onom, o.estado oes
            FROM guia g LEFT JOIN cliente co ON co.id=g.consignatario_id LEFT JOIN cliente re ON re.id=g.remitente_id
            LEFT JOIN estacion o ON o.id=g.origen_id WHERE g.numero=?""", (x["guia_numero"],)).fetchone() if x["guia_numero"] else None
        cuerpo.append(seg("W2", e1=x["inicial"], e2=x["numero"], e3=x["stcc"], e4="RR", e5="W" if (x["stcc"] or "").startswith("37422") else ("L" if x["cargado"] else "E"),
                          e6=str(min(999, round((g["peso_kg"] or 0) / 907.185))) if g else "0", e14=str(x["secuencia"]), e15=x["tipo_aar"]))
        if g:
            cuerpo += [seg("W3", e1=_limpio(g["numero"], 6), e2=g["fecha"].replace("-", ""), e3=_limpio(g["cn"], 12), e4=g["cci"], e5=g["ces"]),
                       seg("W4", e1=_limpio(g["rn"], 12), e2=propio, e3=g["fsac"], e4=g["onom"], e5=g["oes"]),
                       seg("W5", e1=propio, e2=_limpio(est["codigo"], 5), e3=t["ferrocarril"])]
    return guardar_saliente(con, u, t["ferrocarril"], "418", "IC", cuerpo)

@accion("edi", "generar_417", "Generar guía interlineal 417", "edi", ID, "Se genera como prueba (ISA15 = T).", oculta=True)
def generar_417(con, u, d):
    g = una(con, "SELECT * FROM guia WHERE id=?", d["id"], error="Guía inexistente.")
    if g["estado"] not in ("emitida", "activa"):
        raise ReglaError("Primero emite la guía.")
    propio = parametro(con, "ferrocarril_scac")
    ruta = (g["ruta"] or propio).split("-")
    otros = [r for r in ruta if r != propio]
    if not otros:
        raise ReglaError("La ruta no incluye otro ferrocarril: no hay a quién enviar un 417.")
    cli = lambda i: con.execute("SELECT * FROM cliente WHERE id=?", (i or 0,)).fetchone()
    est = lambda i: con.execute("SELECT * FROM estacion WHERE id=?", (i,)).fetchone()
    car = buscar_carro(con, g["inicial"], g["numero_carro"])
    merc = con.execute("SELECT * FROM mercancia WHERE stcc=?", (g["stcc"],)).fetchone()
    f = datetime.now(timezone.utc)
    cuerpo = [seg("BX", e1="00", e2="R", e3="PP" if g["pago"] == "PP" else g["pago"], e4=g["numero"], e5=propio, e6="L", e7="B", e8="N", e12="N"),
              seg("BNX", e1="R", e3="S"),
              seg("N9", e1="BM", e2=g["numero"], e4=g["fecha"].replace("-", ""), e5=f.strftime("%H%M")),
              seg("DTM", e1="168", e2=f.strftime("%Y%m%d"), e3=f.strftime("%H%M"), e4="ET"),
              seg("N7", e1=g["inicial"], e2=g["numero_carro"], e3=g["peso_kg"], e4="N", e5=car["tara_kg"] if car else None, e11="RR",
                  e24=car["tipo_aar"] if car else None)]
    if g["sello"]:
        cuerpo.append(seg("M7", e1=_limpio(g["sello"], 15)))
    cuerpo.append(seg("N8", e1=_limpio(g["numero"], 6), e2=g["fecha"].replace("-", "")))
    for tag, e in (("F9", est(g["origen_id"])), ("D9", est(g["destino_id"]))):
        cuerpo.append(seg(tag, e1=e["fsac"], e2=_limpio(e["nombre"], 30), e3=e["estado"], e8=e["splc"], e9=e["cp"]))
    for rol, cid in (("SH", g["remitente_id"]), ("CN", g["consignatario_id"]), ("PF", g["pagador_id"])):
        c = cli(cid)
        if c:
            cuerpo += [seg("N1", e1=rol, e2=_limpio(c["nombre"], 35), e3="C5", e4=c["cif"]), seg("N3", e1=_limpio(c["direccion"], 30)),
                       seg("N4", e1=_limpio(c["ciudad"], 30), e2=c["estado"], e3=c["cp"], e4=c["pais"])]
    cuerpo += [seg("R2", e1=r, e2="S" if i == 0 else "", e6="R") for i, r in enumerate(ruta)]
    cuerpo += [seg("LX", e1="1"), seg("L5", e1="1", e2=_limpio(merc["descripcion"] if merc else "", 50), e3=g["stcc"], e4="T"),
               seg("L0", e1="1", e4=g["peso_kg"], e5="N", e8=str(g["unidades"] or 1), e9="CLD")]
    return guardar_saliente(con, u, otros[0], "417", "WB", cuerpo)

# ---------------------------------------------------------------- recepción y procesamiento
def _partes(t):
    partes, actual = {}, None
    for s in t["segmentos"]:
        if s[0] == "N1":
            actual = _el(s, 1); partes[actual] = {"nombre": _el(s, 2), "cif": _el(s, 4)}
        elif s[0] == "N3" and actual:
            partes[actual]["direccion"] = _el(s, 1)
        elif s[0] == "N4" and actual:
            partes[actual].update(ciudad=_el(s, 1), estado=_el(s, 2), cp=_el(s, 3), pais=_el(s, 4))
    return partes

def cliente_de(con, p):
    """Busca por CIF, sinónimo o nombre. No crea clientes solo: eso requiere revisión."""
    if not p:
        return None
    r = None
    if p.get("cif"):
        r = con.execute("SELECT id FROM cliente WHERE cif=?", (p["cif"],)).fetchone()
    r = r or con.execute("SELECT cliente_id id FROM sinonimo WHERE UPPER(texto)=?", (p["nombre"].upper(),)).fetchone()
    r = r or con.execute("SELECT id FROM cliente WHERE UPPER(nombre)=?", (p["nombre"].upper(),)).fetchone()
    return r["id"] if r else None

def procesar_418(con, u, t, emisor, mid):
    bax = next((s for s in t["segmentos"] if s[0] == "BAX"), ["BAX"])
    ident = _el(bax, 6) or "SIN ID"
    if con.execute("SELECT 1 FROM tren WHERE identificacion=? AND ferrocarril=? AND estado='anticipado'", (ident, emisor)).fetchone():
        return f"Ya había un consist anticipado {ident}; no se duplicó."
    fecha, hora = _el(bax, 4), _el(bax, 5)
    tid = insertar(con, "tren", {"identificacion": ident, "direccion": "entrada", "ferrocarril": emisor, "estado": "anticipado",
                                 "eta": f"{fecha[:4]}-{fecha[4:6]}-{fecha[6:8]} {hora[:2]}:{hora[2:4]}" if len(fecha) == 8 else None,
                                 "mensaje_id": mid, "creado_en": ahora()})
    carros = []
    for s in t["segmentos"]:
        if s[0] == "W2":
            carros.append({"tren_id": tid, "secuencia": len(carros) + 1, "inicial": _el(s, 1).upper(), "numero": _el(s, 2),
                           "stcc": _el(s, 3) or None, "cargado": int(_el(s, 5) not in ("E", "W") and bool(_el(s, 3))), "tipo_aar": _el(s, 15) or None,
                           "guia_numero": None, "consignatario": None})
        elif s[0] == "W3" and carros:
            carros[-1].update(guia_numero=_el(s, 1), consignatario=_el(s, 3))
    for c in carros:
        insertar(con, "tren_carro", c)
    return f"Consist anticipado #{tid}. Carros: {len(carros)}."

def procesar_417(con, u, t, emisor, mid):
    from .comercial import crear_guia
    segs = {}
    for s in t["segmentos"]:
        segs.setdefault(s[0], s)
    n7, n8, n9, f9, d9, l5 = (segs.get(k, [k]) for k in ("N7", "N8", "N9", "F9", "D9", "L5"))
    inicial, numero = _el(n7, 1).upper(), _el(n7, 2)
    guia_num = _el(n9, 2) if _el(n9, 1) == "BM" else _el(n8, 1)
    previa = con.execute("""SELECT * FROM guia WHERE numero=? AND inicial=? AND numero_carro=? AND origen_captura='edi' AND estado<>'anulada'""",
                         (guia_num, inicial, numero)).fetchone()
    if previa and previa["estado"] != "recibida_edi":
        return f"La guía {guia_num} de {inicial} {numero} ya existía; no se duplicó."
    partes = _partes(t)
    estacion = lambda s: (con.execute("SELECT id FROM estacion WHERE fsac=? OR UPPER(nombre)=?", (_el(s, 1) or "?", _el(s, 2).upper())).fetchone() or {"id": None})["id"]
    ruta = "-".join(_el(s, 1) for s in t["segmentos"] if s[0] == "R2")
    peso = _num(_el(n7, 3))
    car = buscar_carro(con, inicial, numero)
    sello = next((_el(s, 1) for s in t["segmentos"] if s[0] == "M7"), None)
    datos = {"patron_id": None, "inicial": inicial, "numero_carro": numero, "cargado": 1, "remitente_id": cliente_de(con, partes.get("SH")),
             "consignatario_id": cliente_de(con, partes.get("CN")), "pagador_id": cliente_de(con, partes.get("PF")),
             "origen_id": estacion(f9), "destino_id": estacion(d9), "stcc": _el(l5, 3) or None, "peso_kg": peso, "ruta": ruta,
             "sello": sello, "pago": "PP", "referencia": "EDI " + str(mid), "unidades": 1, "block_to": None, "switch_to": None}
    if previa:      # reproceso: completa lo que faltaba, sin pisar correcciones hechas a mano
        from .comercial import guardar_errores
        nuevos = {k: v for k, v in datos.items() if k != "patron_id" and v not in (None, "") and previa[k] in (None, "")}
        actualizar(con, "guia", previa["id"], nuevos)
        gid = previa["id"]
        guardar_errores(con, gid)
    else:
        gid = crear_guia(con, datos, captura="edi", numero=guia_num, estado="recibida_edi")
    hechos = reglas.aplicar(con, u, "edi_entrante", car["id"] if car and car["en_linea"] else None, gid)
    g = con.execute("SELECT errores FROM guia WHERE id=?", (gid,)).fetchone()
    faltan = json.loads(g["errores"])
    if car and car["en_linea"]:
        from .comercial import activar_recibida
        hechos += activar_recibida(con, u, gid)
    desconocidos = [p["nombre"] for k, p in partes.items() if not cliente_de(con, p)]
    return (f"Guía de llegada {guia_num} {'actualizada' if previa else 'creada'} para {inicial} {numero}." + (f" Partes sin cliente en el catálogo: {', '.join(desconocidos)}." if desconocidos else "")
            + (" Reglas: " + "; ".join(hechos) if hechos else "") + (" Pendientes: " + " ".join(faltan) if faltan else ""))

def procesar_997(con, u, t, emisor, mid):
    ak1 = next((s for s in t["segmentos"] if s[0] == "AK1"), None)
    ak9 = next((s for s in t["segmentos"] if s[0] == "AK9"), None)
    if not ak1 or not ak9:
        return "997 sin AK1/AK9: no se pudo relacionar."
    r = con.execute("""SELECT * FROM mensaje_edi WHERE direccion='saliente' AND receptor=? AND grupo=?""", (emisor, _el(ak1, 2))).fetchone()
    if not r:
        return f"997 del grupo {_el(ak1, 2)}: no hay un saliente que corresponda."
    estado = {"A": "aceptado", "E": "aceptado_con_avisos", "P": "aceptado_parcial"}.get(_el(ak9, 1), "rechazado")
    actualizar(con, "mensaje_edi", r["id"], {"estado": estado, "acusado": 1})
    return (f"El saliente #{r['id']} quedó {estado.replace('_', ' ')}. Es un acuse funcional: no confirma que la operación "
            "ocurrió físicamente.")

PROCESADORES = {"417": procesar_417, "418": procesar_418, "997": procesar_997}

def procesar(con, u, mid, a):
    """Solo procesa transacciones sin errores, de un sobre sano."""
    notas = []
    sobre_sano = not a["errores"] and not any(g["errores"] for g in a["grupos"])
    for t in a["transacciones"]:
        fn = PROCESADORES.get(t["tipo"])
        if not sobre_sano or any(e["nivel"] == "error" for e in t["errores"]):
            notas.append(f"{t['tipo']} {t['control']}: no se procesó por sus errores.")
        elif fn:
            notas.append(fn(con, u, t, a["emisor"], mid))
        else:
            notas.append(f"{t['tipo']}: se guarda; este prototipo no lo aplica al inventario.")
    return notas

def conciliar(con, a):
    res = []
    for t in a["transacciones"]:
        for e in t["equipos"]:
            r = buscar_carro(con, e["inicial"], e["numero"])
            via = con.execute("SELECT codigo FROM via WHERE id=?", (r["via_id"] or 0,)).fetchone() if r else None
            res.append({**e, "en_inventario": bool(r and r["en_linea"]), "via": via["codigo"] if via else None})
    return res

@accion("edi", "recibir", "Recibir mensaje", "edi", [C("mensaje", "Pega aquí el mensaje X12", "area", True)],
        "Valida, acusa (997 en borrador) y aplica 417, 418 y 997 que no traigan errores.")
def recibir(con, u, d):
    a = analizar(d["mensaje"])
    dup = con.execute("""SELECT id FROM mensaje_edi WHERE direccion='entrante' AND emisor=? AND receptor=? AND control=? AND estado<>'duplicado'""",
                      (a["emisor"], a["receptor"], a["control"])).fetchone()
    mid = insertar(con, "mensaje_edi", {"direccion": "entrante", "emisor": a["emisor"], "receptor": a["receptor"], "control": a["control"],
        "grupo": a["grupos"][0]["control"] if a["grupos"] else None, "tipos": ",".join(t["tipo"] for t in a["transacciones"]),
        "estado": "duplicado" if dup else "recibido", "original": d["mensaje"], "resultado": "{}", "usuario": u["nombre"], "fecha": ahora()})
    conc = conciliar(con, a)
    notas = [f"Ya recibido como mensaje #{dup['id']}: no se procesó de nuevo."] if dup else procesar(con, u, mid, a)
    estado = "duplicado" if dup else ("con_errores" if graves(a) else "procesado")
    acuse = None if dup else generar_997(a, siguiente_control(con))
    actualizar(con, "mensaje_edi", mid, {"estado": estado, "operativo": _operativo(t["tipo"] for t in a["transacciones"]) if estado == "procesado" else "no_aplica",
                                         "resultado": json.dumps({**a, "notas": notas, "conciliacion": conc, "acuse_997": acuse}, ensure_ascii=False)})
    return {"mensaje": f"Mensaje #{mid}: {estado.replace('_', ' ')}. " + " ".join(notas), "ir": mid}

@accion("edi", "reprocesar", "Reprocesar", "edi", ID, "Vuelve a validar y aplicar un entrante, por ejemplo tras completar catálogos.", oculta=True)
def reprocesar(con, u, d):
    r = una(con, "SELECT * FROM mensaje_edi WHERE id=?", d["id"], error="Mensaje inexistente.")
    if r["direccion"] != "entrante" or r["estado"] in ("duplicado", "correccion"):
        raise ReglaError("Solo se reprocesan entrantes recibidos: no duplicados ni borradores de corrección.")
    a = analizar(r["original"])
    notas = procesar(con, u, r["id"], a)
    previo = json.loads(r["resultado"])
    previo.update(a, notas=notas, conciliacion=conciliar(con, a))
    estado = "con_errores" if graves(a) else "procesado"
    cambios = {"estado": estado, "resultado": json.dumps(previo, ensure_ascii=False)}
    if estado == "procesado" and r["operativo"] not in ("conciliado", "con_discrepancias"):
        cambios["operativo"] = _operativo(t["tipo"] for t in a["transacciones"])
    actualizar(con, "mensaje_edi", r["id"], cambios)
    return {"mensaje": " ".join(notas), "ir": r["id"]}

def _mensaje(con, ident):
    return una(con, "SELECT * FROM mensaje_edi WHERE id=?", ident, error="Mensaje inexistente.")

@accion("edi", "autorizar", "Autorizar para transmisión", "edi", ID + [C("nota", "Nota de la revisión (opcional)")],
        "Confirma que revisaste el mensaje. Lo autoriza una persona distinta de quien lo generó (el administrador puede hacerlo en la demostración).",
        oculta=True)
def autorizar(con, u, d):
    r = _mensaje(con, d["id"])
    if r["direccion"] != "saliente" or r["estado"] not in ("pendiente_autorizacion", "listo"):
        raise ReglaError("Solo se autoriza un saliente pendiente de autorización (sin errores).")
    if r["usuario"] == u["nombre"] and u["rol"] != "admin":
        raise ReglaError("Lo debe autorizar una persona distinta de quien lo generó.")
    actualizar(con, "mensaje_edi", r["id"], {"estado": "autorizado", "autorizado_por": u["nombre"], "autorizado_en": ahora(),
                                             "motivo": d.get("nota") or r["motivo"]})
    return {"mensaje": f"Mensaje #{r['id']} autorizado para transmisión. Envíalo por el canal autorizado y luego márcalo como enviado.", "ir": r["id"]}

@accion("edi", "marcar_enviado", "Marcar como enviado", "edi", ID + [C("canal", "Canal autorizado y folio de envío", req=True)],
        "Úsalo solo después de enviarlo de verdad: el sistema no transmite.", oculta=True)
def marcar_enviado(con, u, d):
    r = _mensaje(con, d["id"])
    if r["direccion"] != "saliente" or r["estado"] != "autorizado":
        raise ReglaError("Solo un saliente autorizado puede marcarse como enviado.")
    actualizar(con, "mensaje_edi", r["id"], {"estado": "enviado", "enviado_por": u["nombre"], "enviado_en": ahora(), "canal": d["canal"]})
    return {"mensaje": f"Mensaje #{r['id']} marcado como enviado. Falta el acuse 997 del socio y, después, la conciliación física.", "ir": r["id"]}

NO_CONCILIABLES = ("pendiente_autorizacion", "listo", "con_errores", "autorizado", "correccion", "reemplazado")

@accion("edi", "conciliar", "Conciliar con lo físico", "edi",
        ID + [C("resultado", "Resultado", req=True, opciones=[("conciliado", "Coincide con lo físico"), ("con_discrepancias", "Hay discrepancias")]),
              C("nota", "Qué se revisó o qué no coincide")],
        "La aceptación operativa: compara el mensaje con lo que se vio en patio o vía. Un acuse 997 no la sustituye.", oculta=True)
def conciliar_mensaje(con, u, d):
    r = _mensaje(con, d["id"])
    if r["operativo"] not in ("pendiente_conciliacion", "con_discrepancias"):
        raise ReglaError("Este mensaje no tiene conciliación operativa pendiente.")
    if r["direccion"] == "saliente" and r["estado"] in NO_CONCILIABLES:
        raise ReglaError("Primero hay que enviarlo: no se concilia lo que no se ha transmitido.")
    if d["resultado"] == "con_discrepancias" and not d.get("nota"):
        raise ReglaError("Describe las discrepancias en la nota.")
    a = analizar(r["original"])
    conc = conciliar(con, a)
    faltan = [f"{c['inicial']} {c['numero']}" for c in conc if not c["en_inventario"]]
    actualizar(con, "mensaje_edi", r["id"], {"operativo": d["resultado"], "conciliado_por": u["nombre"], "conciliado_en": ahora(),
                                             "conciliacion_nota": d.get("nota")})
    aviso = (f" Ojo: {len(faltan)} de {len(conc)} equipos no están en línea en el inventario ({', '.join(faltan[:6])}{'…' if len(faltan) > 6 else ''})."
             if r["direccion"] == "entrante" and faltan else "")
    return {"mensaje": f"Mensaje #{r['id']}: {'conciliado' if d['resultado'] == 'conciliado' else 'registrado con discrepancias'}.{aviso}", "ir": r["id"]}

@accion("edi", "corregir", "Crear corrección", "edi",
        ID + [C("mensaje", "Mensaje corregido (copia; el original no cambia)", "area", True), C("motivo", "Qué se corrigió y por qué", req=True)],
        "Se guarda como un mensaje nuevo ligado al original. Un saliente corregido vuelve a pedir autorización; "
        "un entrante corregido queda como borrador para pedir el reenvío al socio y no se aplica.", oculta=True)
def corregir(con, u, d):
    r = _mensaje(con, d["id"])
    texto = edi_lectura.validar_texto(d["mensaje"])
    if texto.strip() == r["original"].strip():
        raise ReglaError("La corrección es igual al original: no hay cambios.")
    a = analizar(texto)
    tipos = [t["tipo"] for t in a["transacciones"]]
    saliente = r["direccion"] == "saliente"
    nuevo = insertar(con, "mensaje_edi", {"direccion": r["direccion"], "emisor": a["emisor"], "receptor": a["receptor"], "control": a["control"],
        "grupo": a["grupos"][0]["control"] if a["grupos"] else None, "tipos": ",".join(tipos),
        "estado": ("con_errores" if graves(a) else "pendiente_autorizacion") if saliente else "correccion", "original": texto,
        "resultado": json.dumps(a, ensure_ascii=False), "usuario": u["nombre"], "fecha": ahora(),
        "operativo": _operativo(tipos) if saliente else "no_aplica", "deriva_de": r["id"], "motivo": d["motivo"]})
    if saliente and r["estado"] in ("pendiente_autorizacion", "listo", "con_errores", "autorizado"):
        actualizar(con, "mensaje_edi", r["id"], {"estado": "reemplazado", "operativo": "no_aplica"})
    n = graves(a)
    return {"mensaje": f"Corrección guardada como mensaje #{nuevo}; el #{r['id']} se conserva sin cambios." +
            (f" Todavía tiene {n} error{'es' if n != 1 else ''}." if n else "") +
            ("" if saliente else " Es un borrador: no se aplica al inventario."), "ir": nuevo}

ESTADOS = {"recibido": "Recibido", "procesado": "Validado", "duplicado": "Duplicado (no procesado)",
           "pendiente_autorizacion": "Pendiente de autorización", "listo": "Pendiente de autorización", "autorizado": "Autorizado para transmisión",
           "enviado": "Enviado", "aceptado": "Acuse recibido: aceptado", "aceptado_con_avisos": "Acuse recibido: aceptado con avisos",
           "aceptado_parcial": "Acuse recibido: aceptado en parte", "rechazado": "Acuse recibido: rechazado",
           "correccion": "Borrador de corrección", "reemplazado": "Reemplazado por una corrección"}
OPERATIVO = {"pendiente_conciliacion": "Pendiente de conciliación", "conciliado": "Conciliado", "con_discrepancias": "Con discrepancias",
             "no_aplica": "No aplica"}

def estado_texto(r, avisos=False):
    if r["estado"] == "con_errores":
        return "Rechazado (con errores)" if r["direccion"] == "entrante" else "Con errores: no se puede autorizar"
    if r["estado"] == "procesado" and avisos:
        return "Validado con advertencias"
    return ESTADOS.get(r["estado"], r["estado"].replace("_", " "))

PENDIENTES = {"autorizar": "estado IN ('pendiente_autorizacion','listo')", "enviar": "estado='autorizado'",
              "conciliar": "operativo IN ('pendiente_conciliacion','con_discrepancias')", "errores": "estado='con_errores'"}

@vista("edi", "mensajes", "Entrantes y salientes", permiso="edi",
       filtros=[C("direccion", "Sentido", opciones=[("entrante", "Entrantes"), ("saliente", "Salientes")]), C("tipo", "Tipo (417, 418, 997…)"),
                C("pendiente", "Pendientes", opciones=[("autorizar", "Por autorizar"), ("enviar", "Autorizados por enviar"),
                                                       ("conciliar", "Por conciliar"), ("errores", "Con errores")])],
       fila=[("ver_edi", "Abrir"), ("edi.reprocesar", "Reprocesar", {"_reprocesable": True}),
             ("edi.autorizar", "Autorizar", {"Estado": "Pendiente de autorización"}),
             ("edi.marcar_enviado", "Marcar enviado", {"Estado": "Autorizado para transmisión"})],
       nota="Los salientes se generan en modo prueba y no se transmiten. Ningún mensaje queda certificado hasta probarlo con cada socio. "
            "Un acuse 997 es aceptación funcional; la operativa se registra al conciliar.")
def mensajes(con, f):
    sql, args = "SELECT * FROM mensaje_edi WHERE 1=1", []
    if f.get("direccion"):
        sql += " AND direccion=?"; args.append(f["direccion"])
    if f.get("tipo"):
        sql += " AND ','||tipos||',' LIKE ?"; args.append(f"%,{f['tipo']},%")
    if f.get("pendiente") in PENDIENTES:
        sql += " AND " + PENDIENTES[f["pendiente"]]
    out = []
    for r in con.execute(sql + " ORDER BY id DESC LIMIT 300", args):
        avisos = r["estado"] == "procesado" and any(e["nivel"] != "error" for e in todos_seguro(r["resultado"]))
        out.append({"_id": r["id"], "_reprocesable": r["direccion"] == "entrante" and r["estado"] in ("procesado", "con_errores", "recibido"),
                    "#": r["id"], "Sentido": r["direccion"], "Emisor": r["emisor"], "Receptor": r["receptor"], "Tipos": r["tipos"],
                    "Control": r["control"], "Estado": estado_texto(r, avisos), "Acuse 997": "Sí" if r["acusado"] else "",
                    "Operativo": OPERATIVO.get(r["operativo"], "—"), "Corrige a": f"#{r['deriva_de']}" if r["deriva_de"] else "",
                    "Fecha (UTC)": r["fecha"][:16].replace("T", " ")})
    return {"filas": out, "resumen": [("Mensajes", len(out)), ("Con errores", sum(r["Estado"].startswith(("Rechazado", "Con errores")) for r in out)),
                                      ("Por autorizar", sum(r["Estado"] == "Pendiente de autorización" for r in out)),
                                      ("Por conciliar", sum(r["Operativo"] == "Pendiente de conciliación" for r in out))]}

def todos_seguro(resultado):
    try:
        x = json.loads(resultado or "{}")
        return todos(x) if "errores" in x else []
    except (ValueError, KeyError, TypeError):
        return []

def detalle(con, mid):
    r = _mensaje(con, mid)
    x = json.loads(r["resultado"])
    hallazgos = todos(x) if "errores" in x else []
    try:
        segs, a = separar(r["original"]), analizar(r["original"])
    except ReglaError as e:
        segs, a = [], None
        hallazgos = hallazgos or [hallazgo("LECTURA", str(e), "Revisa que el archivo sea X12 completo.")]
    relacion = filas(con, """SELECT id, direccion, tipos, estado, fecha, deriva_de FROM mensaje_edi
                             WHERE id<>? AND (id=? OR deriva_de=? OR (tipos=? AND (emisor=? OR receptor=?))) ORDER BY id DESC LIMIT 25""",
                     r["id"], r["deriva_de"] or 0, r["id"], r["tipos"], r["emisor"], r["receptor"])
    flujo = [(t, por, en) for t, por, en in (("Generado" if r["direccion"] == "saliente" else "Recibido", r["usuario"], r["fecha"]),
             ("Autorizado", r["autorizado_por"], r["autorizado_en"]), ("Enviado" + (f" por {r['canal']}" if r["canal"] else ""), r["enviado_por"], r["enviado_en"]),
             (OPERATIVO.get(r["operativo"], "") + (f": {r['conciliacion_nota']}" if r["conciliacion_nota"] else ""), r["conciliado_por"], r["conciliado_en"])) if en]
    return {"id": r["id"], "direccion": r["direccion"], "estado": r["estado"], "emisor": r["emisor"], "receptor": r["receptor"],
            "estado_texto": estado_texto(r, any(e["nivel"] != "error" for e in hallazgos)), "operativo": r["operativo"] or "",
            "operativo_texto": OPERATIVO.get(r["operativo"], "Sin registro (mensaje anterior a esta versión)"),
            "acusado": bool(r["acusado"]), "deriva_de": r["deriva_de"], "motivo": r["motivo"] or "", "tipos": r["tipos"] or "",
            "flujo": [{"paso": t, "por": por, "en": en[:16].replace("T", " ")} for t, por, en in flujo],
            "relacionados": [{"id": x["id"], "texto": f"#{x['id']} {x['direccion']} {x['tipos'] or ''} · {estado_texto(x)}"
                              + (" (corrección de este)" if x["deriva_de"] == r["id"] else " (original de esta corrección)" if x["id"] == r["deriva_de"] else "")}
                             for x in relacion],
            "resumen": edi_lectura.resumen(a, NOMBRES) if a else "No se pudo leer la estructura del mensaje.",
            "trozos": edi_lectura.trozos(r["original"]),
            "segmentos": edi_lectura.interpretar(r["original"], segs, hallazgos, NOMBRES),
            "control": r["control"], "original": r["original"], "hallazgos": hallazgos, "notas": x.get("notas", []),
            "conciliacion": x.get("conciliacion", []), "acuse_997": x.get("acuse_997"),
            "transacciones": [{"tipo": t["tipo"], "nombre": t["nombre"], "segmentos": len(t["segmentos"]), "equipos": len(t.get("equipos", []))}
                              for t in x.get("transacciones", [])]}

def comparar_mensajes(con, a_id, b_id):
    ra, rb = _mensaje(con, a_id), _mensaje(con, b_id)
    sa, sb = separar(ra["original"]), separar(rb["original"])
    dif = edi_lectura.comparar(sa, sb)
    ea, eb = edi_lectura.equipos(sa), edi_lectura.equipos(sb)
    fmt = lambda xs: [f"{i} {n}" for i, n in sorted(xs)]
    return {"a": {"id": ra["id"], "texto": f"#{ra['id']} {ra['direccion']} {ra['tipos'] or ''}"},
            "b": {"id": rb["id"], "texto": f"#{rb['id']} {rb['direccion']} {rb['tipos'] or ''}"},
            "diferencias": dif, "cambios": sum(d["op"] != "igual" for d in dif),
            "equipos_solo_a": fmt(ea - eb), "equipos_solo_b": fmt(eb - ea), "equipos_comunes": len(ea & eb),
            "nota": "Se comparan segmentos y elementos; los números de control, fechas y horas del sobre suelen cambiar entre envíos."}
