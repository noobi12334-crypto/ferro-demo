"""Inspección de carros desde el teléfono: lista de revisión, observaciones y hasta 3 fotos.

Si algún punto tiene falla, el carro queda en mal orden (con su retención) hasta que se repare.
Las fotos se guardan dentro de la base, así viajan en los respaldos. El teléfono las reduce antes de enviarlas.
"""
import base64, json
from .nucleo import C, ReglaError, accion, actualizar, ahora, filas, insertar, una, vista
from .patio import carro_por_id, evento, retener

PUNTOS = [("frenos", "Frenos y mangueras de aire"), ("ruedas", "Ruedas, ejes y rodamientos"), ("enganches", "Enganches y aparatos de tracción"),
          ("estructura", "Estructura, escaleras y pasamanos"), ("puertas", "Puertas, escotillas y válvulas"), ("sellos", "Sellos"),
          ("placas", "Placas y letreros de peligrosos"), ("fugas", "Sin fugas ni derrames")]
ESTADO_PUNTO = [("bien", "Bien"), ("falla", "Falla"), ("na", "No aplica")]
TIPOS = [("salida", "Antes de salir en tren"), ("llegada", "Al llegar"), ("carga", "Antes de cargar"), ("periodica", "Revisión periódica")]
MAX_FOTOS, MAX_BYTES = 3, 700_000
FIRMAS = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png", b"RIFF": "image/webp"}

CAMPOS = ([C("carro_id", "Carro", "entero", True, "carros"), C("tipo", "Tipo de inspección", req=True, opciones=TIPOS, valor="salida")]
          + [C("p_" + k, t, "punto", True, ESTADO_PUNTO) for k, t in PUNTOS]
          + [C("nota", "Observaciones (obligatorias si hay falla)"), C("fotos", "Fotos (hasta 3)", "foto")])

def _fotos(texto):
    """Recibe la lista JSON de fotos como «data:image/jpeg;base64,...» y devuelve [(bytes, tipo)]."""
    if not texto:
        return []
    try:
        lista = json.loads(texto)
        assert isinstance(lista, list)
    except (ValueError, AssertionError):
        raise ReglaError("Las fotos llegaron dañadas. Vuelve a tomarlas.", 400)
    if len(lista) > MAX_FOTOS:
        raise ReglaError(f"Máximo {MAX_FOTOS} fotos por inspección.", 400)
    out = []
    for x in lista:
        try:
            cabeza, datos = str(x).split(",", 1)
            assert cabeza.startswith("data:image/") and cabeza.endswith(";base64")
            crudo = base64.b64decode(datos, validate=True)
        except Exception:
            raise ReglaError("Una de las fotos no es una imagen válida.", 400)
        tipo = next((t for firma, t in FIRMAS.items() if crudo.startswith(firma)), None)
        if not tipo:
            raise ReglaError("Una de las fotos no es JPG, PNG ni WebP.", 400)
        if len(crudo) > MAX_BYTES:
            raise ReglaError("Una foto es demasiado grande. Tómala de nuevo (el teléfono la reduce sola).", 400)
        out.append((crudo, tipo))
    return out

@accion("patio", "inspeccionar", "Inspeccionar un carro", "mover", CAMPOS,
        "Revisa cada punto y toca Bien, Falla o No aplica. Si algo tiene falla, el carro queda en mal orden hasta que se repare. "
        "Puedes tomar fotos con la cámara del teléfono.")
def inspeccionar(con, u, d):
    c = carro_por_id(con, d["carro_id"])
    if not c["en_linea"]:
        raise ReglaError("Ese carro ya no está en línea.")
    puntos = {k: d["p_" + k] for k, _ in PUNTOS}
    fallas = [t for k, t in PUNTOS if puntos[k] == "falla"]
    nota = (d.get("nota") or "").strip()
    if fallas and not nota:
        raise ReglaError("Hay fallas: describe en «Observaciones» qué encontraste.", 400)
    fotos = _fotos(d.get("fotos"))
    resultado = "falla" if fallas else "aprobado"
    iid = insertar(con, "inspeccion", {"carro_id": c["id"], "tipo": d["tipo"], "resultado": resultado, "puntos": json.dumps(puntos),
                                       "nota": nota or None, "via_id": c["via_id"], "creada_por": u["nombre"], "creada_en": ahora()})
    for crudo, tipo in fotos:
        insertar(con, "inspeccion_foto", {"inspeccion_id": iid, "tipo": tipo, "datos": crudo})
    tipo_txt = dict(TIPOS)[d["tipo"]].lower()
    marca = f"{c['inicial']} {c['numero']}"
    if fallas:
        motivo = "Inspección: " + ", ".join(fallas) + ". " + nota
        evento(con, u, c["id"], "inspeccion", c["via_id"], c["via_id"], nota=f"Con falla ({tipo_txt}): {motivo}")
        if not c["mal_orden"]:
            actualizar(con, "carro", c["id"], {"mal_orden": 1})
            retener(con, "mal_orden", c["id"], motivo=motivo[:300])
            evento(con, u, c["id"], "mal_orden", c["via_id"], c["via_id"], nota=motivo[:300])
        return {"mensaje": f"Inspección #{iid} guardada. {marca} quedó en mal orden por: {', '.join(fallas)}."
                           + (f" Fotos: {len(fotos)}." if fotos else "")}
    actualizar(con, "carro", c["id"], {"inspeccion_pendiente": 0})
    evento(con, u, c["id"], "inspeccion", c["via_id"], c["via_id"], nota=f"Aprobada ({tipo_txt})" + (f": {nota}" if nota else ""))
    return {"mensaje": f"Inspección #{iid} guardada: {marca} sin fallas." + (f" Fotos: {len(fotos)}." if fotos else "")}

@vista("patio", "inspecciones", "Inspecciones",
       filtros=[C("equipo", "Equipo (inicial y número)"), C("resultado", "Resultado", opciones=[("aprobado", "Sin fallas"), ("falla", "Con falla")])],
       nota="Inspecciones registradas, la más reciente primero. Toca una foto para verla en grande.")
def inspecciones(con, f):
    sql = """SELECT i.*, c.inicial, c.numero, v.codigo via, e.codigo est,
                    (SELECT GROUP_CONCAT(id) FROM inspeccion_foto WHERE inspeccion_id=i.id) fotos
             FROM inspeccion i JOIN carro c ON c.id=i.carro_id LEFT JOIN via v ON v.id=i.via_id LEFT JOIN estacion e ON e.id=v.estacion_id WHERE 1=1"""
    args = []
    if f.get("equipo"):
        sql += " AND REPLACE(c.inicial||c.numero,' ','')=?"; args.append(f["equipo"].upper().replace(" ", "").replace("-", ""))
    if f.get("resultado"):
        sql += " AND i.resultado=?"; args.append(f["resultado"])
    nombres = dict(PUNTOS)
    out = []
    for i in filas(con, sql + " ORDER BY i.id DESC LIMIT 300", *args):
        puntos = json.loads(i["puntos"] or "{}")
        fotos = [int(x) for x in (i["fotos"] or "").split(",") if x]
        out.append({"#": i["id"], "Fecha": i["creada_en"][:16].replace("T", " "), "Equipo": f"{i['inicial']} {i['numero']}",
                    "Dónde": f"{i['est']} · vía {i['via']}" if i["via"] else "", "Tipo": dict(TIPOS).get(i["tipo"], i["tipo"]),
                    "Resultado": "Con falla" if i["resultado"] == "falla" else "Sin fallas",
                    "Fallas": ", ".join(nombres.get(k, k) for k, v in puntos.items() if v == "falla"),
                    "Observaciones": i["nota"] or "", "Inspeccionó": i["creada_por"], "Fotos": len(fotos), "_fotos": fotos})
    return {"filas": out, "resumen": [("Inspecciones", len(out)), ("Con falla", sum(r["Resultado"] == "Con falla" for r in out))]}

def foto(con, ident):
    r = una(con, "SELECT tipo, datos FROM inspeccion_foto WHERE id=?", ident, error="Esa foto no existe.")
    return r["datos"], r["tipo"]
