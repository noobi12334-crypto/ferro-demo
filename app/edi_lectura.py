"""Lectura de X12 para personas: segmentos y elementos en español, trozos del original y comparación de mensajes.

Nada aquí cambia un mensaje. Los nombres de los elementos son los del estándar X12 para el sobre y, para 417/418, los
que usa este programa al validar y generar según las guías de CN 8030. Un elemento sin nombre conocido se muestra
como «Elemento NN»: no se inventa su significado.
"""
import difflib
from .nucleo import ReglaError

def _e(*nombres):
    return {i + 1: n for i, n in enumerate(nombres) if n}

SEGMENTOS = {
    "ISA": ("Encabezado del intercambio", _e("Calificador de autorización", "Información de autorización", "Calificador de seguridad",
            "Información de seguridad", "Calificador del emisor", "Emisor", "Calificador del receptor", "Receptor", "Fecha (AAMMDD)",
            "Hora (HHMM)", "Separador de repetición o estándar", "Versión del sobre", "Número de control del intercambio",
            "¿Pide acuse técnico (TA1)?", "Uso (P producción, T prueba)", "Separador de subelementos")),
    "GS": ("Encabezado del grupo funcional", _e("Código funcional", "Emisor de la aplicación", "Receptor de la aplicación", "Fecha",
           "Hora", "Número de control del grupo", "Agencia responsable", "Versión")),
    "ST": ("Inicio de transacción", _e("Tipo de transacción", "Número de control de la transacción")),
    "SE": ("Fin de transacción", _e("Segmentos declarados (de ST a SE)", "Número de control de la transacción")),
    "GE": ("Fin del grupo funcional", _e("Transacciones declaradas", "Número de control del grupo")),
    "IEA": ("Fin del intercambio", _e("Grupos declarados", "Número de control del intercambio")),
    # 417
    "BX": ("Inicio de la guía ferroviaria", _e("Propósito de la transacción", "Método de transporte", "Forma de pago",
           "Identificación del embarque", "SCAC del ferrocarril", "Unidad de peso")),
    "BNX": ("Información adicional del embarque ferroviario", {}),
    "N9": ("Referencia", _e("Calificador de la referencia", "Número de referencia", "Descripción", "Fecha", "Hora")),
    "DTM": ("Fecha y hora", _e("Calificador de la fecha", "Fecha", "Hora", "Zona horaria")),
    "N7": ("Datos del equipo", {1: "Inicial del equipo", 2: "Número del equipo", 3: "Peso", 4: "Calificador del peso", 5: "Tara",
           11: "Código de propiedad", 15: "Longitud", 24: "Tipo de carro AAR"}),
    "M7": ("Sellos", _e("Número de sello", "Número de sello", "Número de sello", "Número de sello")),
    "N8": ("Guía de referencia", _e("Número de guía", "Fecha de guía")),
    "F9": ("Estación de origen", {1: "FSAC", 2: "Estación", 3: "Estado", 8: "SPLC", 9: "Código postal"}),
    "D9": ("Estación de destino", {1: "FSAC", 2: "Estación", 3: "Estado", 8: "SPLC", 9: "Código postal"}),
    "N1": ("Parte del embarque", _e("Papel de la parte", "Nombre", "Calificador de la identificación", "Identificación")),
    "N2": ("Nombre adicional", _e("Nombre", "Nombre")),
    "N3": ("Dirección", _e("Dirección", "Dirección (continuación)")),
    "N4": ("Ciudad y estado", _e("Ciudad", "Estado", "Código postal", "País")),
    "PER": ("Contacto", _e("Función del contacto", "Nombre")),
    "R2": ("Ruta", _e("SCAC del ferrocarril", "Papel en la ruta")),
    "LX": ("Renglón", _e("Número de renglón")),
    "L5": ("Descripción de la mercancía", _e("Renglón", "Descripción", "Código de mercancía", "Tipo de código")),
    "L0": ("Cantidades del renglón", {1: "Renglón", 4: "Peso", 5: "Calificador del peso", 8: "Cantidad", 9: "Tipo de empaque"}),
    # 418
    "BAX": ("Inicio del consist anticipado", {1: "SPLC del punto", 4: "Fecha", 5: "Hora", 6: "Identificación del tren", 7: "SPLC"}),
    "W1": ("Bloque", _e("Identificación del bloque")),
    "W2": ("Carro del consist", {1: "Inicial", 2: "Número", 3: "Mercancía (STCC)", 4: "Propiedad", 5: "Estado del equipo",
           6: "Toneladas netas", 14: "Posición en el tren", 15: "Tipo de carro AAR"}),
    "W3": ("Guía del carro", _e("Número de guía", "Fecha de guía", "Consignatario", "Ciudad", "Estado")),
    "W4": ("Origen del carro", _e("Remitente", "Ferrocarril", "FSAC de origen", "Estación de origen", "Estado")),
    "W5": ("Intercambio del carro", _e("Ferrocarril que entrega", "Estación", "Ferrocarril que recibe")),
    # 997
    "AK1": ("Grupo que se acusa", _e("Código funcional", "Número de control del grupo")),
    "AK2": ("Transacción que se acusa", _e("Tipo de transacción", "Número de control")),
    "AK3": ("Segmento con error", _e("Segmento", "Posición del segmento", "Lazo", "Código de error")),
    "AK4": ("Elemento con error", _e("Posición del elemento", "Referencia del elemento", "Código de error", "Copia del dato")),
    "AK5": ("Resultado de la transacción", _e("Resultado")),
    "AK9": ("Resultado del grupo", _e("Resultado", "Transacciones incluidas", "Transacciones recibidas", "Transacciones aceptadas")),
}

SIGNIFICADOS = {
    "ISA15": {"P": "Producción", "T": "Prueba"},
    "ISA14": {"0": "No", "1": "Sí"},
    "GS01": {"IC": "Consist anticipado (418)", "WB": "Guía ferroviaria (417)", "FA": "Acuse funcional (997)"},
    "ST01": None,           # se llena con NOMBRES
    "N101": {"SH": "Remitente", "CN": "Consignatario", "PF": "Pagador del flete", "BT": "Facturar a"},
    "N103": {"C5": "CIF (identificación del cliente)"},
    "N901": {"BM": "Número de carta de porte"},
    "L504": {"T": "STCC"},
    "W205": {"L": "Cargado", "E": "Vacío", "W": "Vacío con flete (según la guía 418)"},
    "R202": {"S": "Ferrocarril de origen"},
    "AK501": {"A": "Aceptada", "E": "Aceptada con errores", "R": "Rechazada"},
    "AK901": {"A": "Aceptado", "E": "Aceptado con errores", "P": "Aceptado parcialmente", "R": "Rechazado"},
    "BX03": {"PP": "Pagado por adelantado", "CC": "Por cobrar"},
}
OCULTOS = {"ISA02", "ISA04"}          # información de autorización y seguridad: no se muestra en la interpretación

def trozos(texto):
    """El original exacto partido por segmento: ''.join(t for t, _ in trozos(texto)) == texto. n = número de segmento o None."""
    limpio = texto.lstrip("﻿ \r\n\t")
    out = [(texto[:len(texto) - len(limpio)], None)] if len(limpio) < len(texto) else []
    if not limpio.startswith("ISA") or len(limpio) < 20:
        return [(texto, None)]
    partes = limpio.split(limpio[3], 16)
    fin = partes[16][1] if len(partes) > 16 and len(partes[16]) > 1 else "~"
    pedazos, n = limpio.split(fin), 0
    for i, p in enumerate(pedazos):
        pieza = p + (fin if i < len(pedazos) - 1 else "")
        if p.strip():
            n += 1
            out.append((pieza, n))
        elif pieza:
            out.append((pieza, None))
    return [x for x in out if x[0]]

def interpretar(texto, segmentos, hallazgos, nombres):
    """segmentos: lista de listas (como edi.separar). Devuelve un renglón por segmento con sus elementos en español."""
    por_seg = {}
    for i, e in enumerate(hallazgos):
        if e.get("segmento"):
            por_seg.setdefault(e["segmento"], []).append(i)
    out = []
    for n, s in enumerate(segmentos, 1):
        tag = s[0].strip()
        nombre, elementos = SEGMENTOS.get(tag, (None, {}))
        els = []
        for i, v in enumerate(s[1:], 1):
            v = v.strip()
            ref = f"{tag}{i:02d}"
            if not v:
                continue
            if ref in OCULTOS:
                v, significado = "••••", "Oculto en la interpretación (consulta el original si estás autorizado)"
            elif ref == "ST01":
                significado = nombres.get(v, "Tipo no catalogado")
            else:
                significado = (SIGNIFICADOS.get(ref) or {}).get(v, "")
            els.append({"ref": ref, "nombre": elementos.get(i, f"Elemento {i:02d}"), "valor": v, "significado": significado})
        out.append({"n": n, "tag": tag, "nombre": nombre or "Segmento no catalogado en este programa", "elementos": els,
                    "hallazgos": por_seg.get(n, [])})
    return out

def resumen(a, nombres):
    """Una explicación corta en español, armada solo con los datos del mensaje."""
    partes = [f"Intercambio de {a['emisor'] or '¿?'} para {a['receptor'] or '¿?'}, control {a['control'] or '¿?'}"
              + (", marcado como PRUEBA" if a.get("uso") == "T" else ", marcado como PRODUCCIÓN" if a.get("uso") == "P" else "") + "."]
    for t in a["transacciones"]:
        texto = f"Transacción {t['tipo']} ({nombres.get(t['tipo'], 'tipo no catalogado')}), versión {t['version'] or 'no indicada'}"
        eq = t.get("equipos") or []
        if eq:
            texto += f", con {len(eq)} equipo{'s' if len(eq) != 1 else ''}: " + ", ".join(f"{e['inicial']} {e['numero']}" for e in eq[:8]) + ("…" if len(eq) > 8 else "")
        partes.append(texto + ".")
    errores = [e for e in todos_(a) if e["nivel"] == "error"]
    avisos = [e for e in todos_(a) if e["nivel"] != "error"]
    partes.append(f"{len(errores)} error{'es' if len(errores) != 1 else ''} y {len(avisos)} aviso{'s' if len(avisos) != 1 else ''} en las reglas que revisa el programa."
                  if errores or avisos else "Sin observaciones en las reglas que revisa el programa.")
    return " ".join(partes)

def todos_(a):
    return a["errores"] + [e for g in a["grupos"] for e in g["errores"]] + [e for t in a["transacciones"] for e in t["errores"]]

def comparar(seg_a, seg_b):
    """Diferencias segmento por segmento (los separadores no cuentan) y por elemento cuando un segmento cambió."""
    plano = lambda segs: ["*".join(x.strip() for x in s) for s in segs]
    pa, pb = plano(seg_a), plano(seg_b)
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, pa, pb, autojunk=False).get_opcodes():
        if op == "equal":
            out.append({"op": "igual", "cuantos": a2 - a1, "a": a1 + 1, "b": b1 + 1})
            continue
        for k in range(max(a2 - a1, b2 - b1)):
            i, j = a1 + k, b1 + k
            sa = seg_a[i] if i < a2 else None
            sb = seg_b[j] if j < b2 else None
            r = {"op": "cambiado" if sa and sb else ("quitado" if sa else "agregado"),
                 "a": i + 1 if sa else None, "b": j + 1 if sb else None,
                 "texto_a": pa[i] if sa else "", "texto_b": pb[j] if sb else ""}
            if sa and sb and sa[0].strip() == sb[0].strip():
                tag = sa[0].strip()
                nombres = SEGMENTOS.get(tag, (None, {}))[1]
                r["elementos"] = [{"ref": f"{tag}{p:02d}", "nombre": nombres.get(p, f"Elemento {p:02d}"),
                                   "a": "••••" if f"{tag}{p:02d}" in OCULTOS else va, "b": "••••" if f"{tag}{p:02d}" in OCULTOS else vb}
                                  for p in range(1, max(len(sa), len(sb)))
                                  for va, vb in [((sa[p] if p < len(sa) else "").strip(), (sb[p] if p < len(sb) else "").strip())] if va != vb]
            out.append(r)
    return out

def equipos(segs):
    return {(s[1].strip(), s[2].strip()) for s in segs if s and s[0].strip() in ("N7", "W2") and len(s) > 2}

def validar_texto(texto):
    if not isinstance(texto, str) or not texto.strip():
        raise ReglaError("El mensaje está vacío.", 400)
    if len(texto) > 2_000_000:
        raise ReglaError("El mensaje es demasiado grande (máximo 2 MB).", 400)
    return texto
