"""Catálogos maestros: alta, cambio, baja con bitácora e importación desde CSV."""
import csv, io, re, sqlite3
from .nucleo import C, ReglaError, accion, actualizar, anotar_borrado, fuente, insertar, una, vista
from .peligrosos import CLASES, GRUPOS, normalizar_mercancia

SI_NO = "casilla"
TIPOS_VIA = [("recepcion", "Recepción"), ("clasificacion", "Clasificación"), ("carga", "Carga y descarga"), ("cliente", "Espuela de cliente"),
             ("taller", "Taller"), ("rampa", "Rampa intermodal"), ("intercambio", "Intercambio"), ("principal", "Vía principal"), ("almacen", "Almacenamiento"),
             ("combustible", "Descarga de combustibles"), ("contenedores", "Patio de contenedores")]
TIPOS_ESTACION = [("estacion", "Estación de paso"), ("terminal_carga", "Terminal de carga"), ("terminal_intermodal", "Terminal intermodal o multimodal"),
                  ("terminal_combustibles", "Terminal de combustibles"), ("patio", "Patio de maniobras"), ("taller", "Taller o base de mantenimiento"),
                  ("conexion", "Conexión con otro ferrocarril"), ("puerto", "Puerto")]
SECTORES = [("combustibles", "Combustibles y energía"), ("construccion", "Construcción y cemento"), ("agroindustria", "Agroindustria y granos"),
            ("turismo", "Hotelería, restaurantes y turismo"), ("comercio", "Comercio y abasto"), ("manufactura", "Manufactura e industria"),
            ("logistica", "Logística, puerto y agentes de carga"), ("gobierno", "Gobierno"), ("otro", "Otro")]
RFC = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$")      # 12 (moral) o 13 (física) caracteres
CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ID = [C("id", "Registro", "entero", True, valor="oculto")]
REFERENCIAS = {"clientes": "cliente", "estaciones": "estacion", "tramos": "tramo"}     # opciones que apuntan a otro catálogo

CATALOGOS = [
    ("tramo", "Tramos y ramales", [C("codigo", "Código", req=True), C("nombre", "Nombre", req=True), C("origen", "Desde"), C("destino", "Hasta"),
        C("km_inicio", "Km inicial", "numero"), C("km_fin", "Km final", "numero"), C("carga", "Con servicio de carga", SI_NO, valor=1)]),
    ("estacion", "Estaciones y terminales", [C("codigo", "Código", req=True), C("nombre", "Nombre", req=True),
        C("tipo", "Tipo", opciones=TIPOS_ESTACION, valor="estacion"), C("tramo_id", "Tramo", "entero", opciones="tramos"),
        C("km", "Kilómetro (cadenamiento)", "numero"), C("municipio", "Municipio"), C("estado", "Estado"), C("pais", "País"),
        C("especialidad", "Qué maneja (combustibles, contenedores…)"), C("fsac", "FSAC"), C("splc", "SPLC"), C("cp", "Código postal"),
        C("intercambio", "Punto de intercambio", SI_NO), C("activa", "En operación", SI_NO, valor=1)]),
    ("distancia", "Distancias", [C("origen_id", "Desde", "entero", True, "estaciones"), C("destino_id", "Hasta", "entero", True, "estaciones"),
        C("km", "Kilómetros por vía", "numero", True), C("nota", "De dónde sale el dato")]),
    ("via", "Vías", [C("estacion_id", "Estación", "entero", True, "estaciones"), C("codigo", "Código", req=True), C("nombre", "Nombre", req=True),
        C("tipo", "Tipo", req=True, opciones=TIPOS_VIA), C("longitud_m", "Longitud (m)", "numero", True),
        C("cliente_id", "Cliente atendido", "entero", opciones="clientes")]),
    ("cliente", "Clientes", [C("codigo", "Código", req=True), C("nombre", "Nombre o razón social", req=True), C("rfc", "RFC"),
        C("sector", "Sector", opciones=SECTORES), C("contacto", "Persona de contacto"), C("telefono", "Teléfono"), C("correo", "Correo"),
        C("direccion", "Dirección"), C("ciudad", "Ciudad"), C("estado", "Estado"), C("cp", "Código postal"), C("pais", "País"),
        C("cif", "CIF (13, para EDI)"), C("credito_detenido", "Crédito detenido", SI_NO)]),
    ("sinonimo", "Sinónimos de clientes", [C("texto", "Como llega escrito", req=True), C("cliente_id", "Cliente", "entero", True, "clientes")]),
    ("ferrocarril", "Ferrocarriles y socios EDI", [C("scac", "SCAC", req=True), C("nombre", "Nombre", req=True), C("socio_edi", "Socio EDI", SI_NO),
        C("envia_997", "Enviarle 997", SI_NO)]),
    ("mercancia", "Mercancías (STCC)", [C("stcc", "STCC", req=True), C("descripcion", "Descripción", req=True), C("peligrosa", "Peligrosa", SI_NO),
        C("onu", "Número ONU (si es peligrosa)"), C("nombre_envio", "Nombre de envío"), C("clase", "Clase de riesgo", opciones=CLASES),
        C("riesgo_secundario", "Riesgo secundario", opciones=CLASES), C("grupo_embalaje", "Grupo de embalaje", opciones=GRUPOS),
        C("gre", "Guía GRE de emergencia")]),
    ("cargo", "Cargos incidentales", [C("codigo", "Código", req=True), C("descripcion", "Descripción", req=True), C("importe", "Importe", "numero", True)]),
    ("demora_regla", "Reglas de demora", [C("codigo", "Código", req=True), C("cliente_id", "Cliente (vacío = general)", "entero", opciones="clientes"),
        C("dias_libres", "Días libres", "entero", True), C("tarifa_dia", "Tarifa por día", "numero", True)]),
    ("tipo_retencion", "Colas de retención", [C("codigo", "Código", req=True), C("nombre", "Nombre", req=True), C("impide_salida", "Impide la salida", SI_NO)]),
    ("condicion_envio", "Códigos de condición de envío", [C("codigo", "Código", req=True), C("titulo", "Título", req=True), C("tema", "Tema"),
        C("categoria", "Categoría")]),
]

def _fijar(tabla, titulo, campos):
    def normalizar(con, d):
        for k in ("codigo", "scac"):
            if d.get(k) and tabla != "tipo_retencion":
                d[k] = d[k].upper()
        if tabla == "mercancia" and not (d["stcc"].isdigit() and len(d["stcc"]) == 7):
            raise ReglaError("El STCC debe tener 7 dígitos.", 400)
        if tabla == "mercancia" and (error := normalizar_mercancia(d)):
            raise ReglaError(error, 400)
        if tabla == "cliente" and d.get("cif") and len(d["cif"]) != 13:
            raise ReglaError("El CIF debe tener 13 caracteres.", 400)
        if tabla == "estacion" and "tipo" in d and not d["tipo"]:
            d["tipo"] = "estacion"
        if d.get("rfc"):
            d["rfc"] = d["rfc"].upper().replace(" ", "").replace("-", "")
            if not RFC.match(d["rfc"]):
                raise ReglaError("El RFC no es válido: 12 caracteres para una empresa o 13 para una persona (ej. ABC010203XY1).", 400)
        if d.get("correo") and not CORREO.match(d["correo"]):
            raise ReglaError("El correo no es válido.", 400)
        if d.get("km_inicio") is not None and d.get("km_fin") is not None and d["km_fin"] < d["km_inicio"]:
            raise ReglaError("El kilómetro final no puede ser menor que el inicial.", 400)
        if tabla == "distancia":
            if d["origen_id"] == d["destino_id"]:
                raise ReglaError("Desde y hasta deben ser estaciones distintas.", 400)
            if not d["km"] or d["km"] <= 0:
                raise ReglaError("Los kilómetros deben ser mayores que cero.", 400)
            if con.execute("SELECT 1 FROM distancia WHERE origen_id=? AND destino_id=?", (d["destino_id"], d["origen_id"])).fetchone():
                raise ReglaError("Esa distancia ya está capturada en sentido contrario; edita ese registro.", 400)
        if "longitud_m" in d and not d["longitud_m"]:
            raise ReglaError("La longitud debe ser mayor que cero.", 400)
        return d

    def guardar(con, d, ident=None):
        d = normalizar(con, d)
        try:
            if ident:
                actualizar(con, tabla, ident, d)
            else:
                insertar(con, tabla, d)
        except sqlite3.IntegrityError:
            raise ReglaError("Ya existe un registro con ese código, o hace referencia a algo que no existe.")

    def ver(con, f):
        out = []
        for r in con.execute(f"SELECT * FROM {tabla} ORDER BY 2"):
            fila = {"_id": r["id"], "_valores": {c["nombre"]: r[c["nombre"]] for c in campos}}
            for c in campos:
                v = r[c["nombre"]]
                if c["tipo"] == SI_NO:
                    v = "Sí" if v else "No"
                elif isinstance(c["opciones"], str) and c["opciones"] in REFERENCIAS:
                    x = con.execute(f"SELECT codigo FROM {REFERENCIAS[c['opciones']]} WHERE id=?", (v,)).fetchone()
                    v = x["codigo"] if x else ""
                elif isinstance(c["opciones"], list) and v is not None:
                    v = dict(c["opciones"]).get(v, v)
                fila[c["titulo"].split(" (vacío")[0]] = "" if v is None else v
            out.append(fila)
        return out

    vista("catalogos", tabla, titulo, fila=[(f"catalogos.editar_{tabla}", "Editar"), (f"catalogos.eliminar_{tabla}", "Eliminar")])(ver)

    accion("catalogos", f"nuevo_{tabla}", f"Nuevo registro", "maestros", campos)(lambda con, u, d: guardar(con, d))

    def editar(con, u, d):
        ident = d.pop("id")
        una(con, f"SELECT 1 FROM {tabla} WHERE id=?", ident, error="Registro inexistente.")
        guardar(con, d, ident)
    accion("catalogos", f"editar_{tabla}", "Editar registro", "maestros", ID + campos, oculta=True)(editar)

    def eliminar(con, u, d):
        r = una(con, f"SELECT * FROM {tabla} WHERE id=?", d["id"], error="Registro inexistente.")
        try:
            con.execute(f"DELETE FROM {tabla} WHERE id=?", (r["id"],))
        except sqlite3.IntegrityError:
            raise ReglaError("No se puede borrar: el registro está en uso.")
        anotar_borrado(con, u, f"catálogo {titulo}", d["motivo"], dict(r))
    accion("catalogos", f"eliminar_{tabla}", "Eliminar registro", "maestros", ID + [C("motivo", "Motivo", req=True)], oculta=True)(eliminar)

    def importar(con, u, d):
        texto = d["mensaje"].lstrip("﻿")
        primera = texto.splitlines()[0]
        sep = max(";\t,", key=primera.count)
        lector = csv.DictReader(io.StringIO(texto), delimiter=sep)
        nombres = {c["nombre"] for c in campos}
        cabecera = {(h or "").strip().lower() for h in lector.fieldnames or []}
        faltan = [c["nombre"] for c in campos if c["req"] and c["nombre"] not in cabecera
                  and c["nombre"].replace("_id", "") not in cabecera]
        if faltan:
            raise ReglaError("Faltan columnas en el primer renglón: " + ", ".join(faltan), 400)
        nuevos = cambiados = 0
        from .nucleo import limpiar
        llave = campos[1 if tabla == "via" else 0]["nombre"]
        for i, r in enumerate(lector, 2):
            r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if k}
            for campo, t, tabla_ref in (("cliente_id", "cliente", "cliente"), ("estacion_id", "estacion", "estacion"),
                                        ("tramo_id", "tramo", "tramo"), ("origen_id", "origen", "estacion"), ("destino_id", "destino", "estacion")):
                if campo in nombres and r.get(t):
                    x = con.execute(f"SELECT id FROM {tabla_ref} WHERE codigo=?", (r[t].upper(),)).fetchone()
                    if not x:
                        raise ReglaError(f"Renglón {i}: no existe {t} «{r[t]}».", 400)
                    r[campo] = x["id"]
            try:
                datos = limpiar(campos, r)
                for c in campos:            # columnas ausentes no pisan lo que ya había
                    if c["nombre"] not in r:
                        datos.pop(c["nombre"], None)
                previo = None
                if datos.get(llave) is not None:
                    donde, args = f"UPPER({llave})=UPPER(?)", [datos[llave]]
                    if tabla == "via":
                        donde, args = donde + " AND estacion_id=?", args + [datos["estacion_id"]]
                    previo = con.execute(f"SELECT id FROM {tabla} WHERE {donde}", args).fetchone()
                guardar(con, datos, previo["id"] if previo else None)
                cambiados += bool(previo); nuevos += not previo
            except ReglaError as e:
                raise ReglaError(f"Renglón {i}: {e} No se importó nada.", 400)
        return {"mensaje": f"Importados {nuevos} nuevos y {cambiados} actualizados."}
    ayuda = "Primer renglón con los nombres de columna: " + ", ".join(c["nombre"].replace("_id", "") for c in campos)
    accion("catalogos", f"importar_{tabla}", "Importar CSV", "maestros", [C("mensaje", "Contenido del CSV", "area", True)], ayuda)(importar)

for _t, _titulo, _campos in CATALOGOS:
    _fijar(_t, _titulo, _campos)

@fuente("tramos")
def _tramos(con):
    return [(r["id"], f"{r['codigo']} · {r['nombre']}") for r in con.execute("SELECT * FROM tramo ORDER BY codigo")]

# ---------------------------------------------------------------- red de Tren Maya
from .red_tren_maya import DISTANCIAS_TM, TERMINALES_TM, TRAMOS_TM, VIAS_EJEMPLO_TM   # noqa: E402

@accion("catalogos", "tramo__red_tren_maya", "Cargar tramos y terminales de Tren Maya", "maestros",
        nota="Agrega los 7 tramos, los ramales de Poxilá y las 5 terminales de carga anunciadas (Palenque, Poxilá, Progreso, Cancún "
             "y Chetumal). No cambia ni borra lo que ya exista con el mismo código. Los kilómetros y alcances son preliminares: "
             "revísalos con el área de operación.")
def red_tren_maya(con, u, d):
    nuevos, omitidos = [], []
    tramo_id = {}
    for codigo, nombre, origen, destino, km0, km1, carga in TRAMOS_TM:
        r = con.execute("SELECT id FROM tramo WHERE codigo=?", (codigo,)).fetchone()
        if r:
            omitidos.append(codigo)
            tramo_id[codigo] = r["id"]
            continue
        tramo_id[codigo] = insertar(con, "tramo", {"codigo": codigo, "nombre": nombre, "origen": origen, "destino": destino,
                                                   "km_inicio": km0, "km_fin": km1, "carga": carga})
        nuevos.append(codigo)
    for codigo, nombre, tipo, tramo, municipio, estado, especialidad, intercambio in TERMINALES_TM:
        if con.execute("SELECT 1 FROM estacion WHERE codigo=?", (codigo,)).fetchone():
            omitidos.append(codigo)
            continue
        insertar(con, "estacion", {"codigo": codigo, "nombre": nombre, "tipo": tipo, "tramo_id": tramo_id[tramo], "municipio": municipio,
                                   "estado": estado, "pais": "MX", "especialidad": especialidad, "intercambio": intercambio, "activa": 1})
        nuevos.append(codigo)
    mensaje = f"Se agregaron {len(nuevos)} registros."
    if omitidos:
        mensaje += f" Ya existían y no se tocaron: {', '.join(omitidos)}."
    return {"mensaje": mensaje + " Faltan las vías de cada terminal: agrégalas en la pestaña «Vías» o usa «Agregar vías de ejemplo»."}

@accion("catalogos", "via__tren_maya", "Agregar vías de ejemplo a las terminales de Tren Maya", "maestros",
        nota="Solo para las terminales que todavía no tienen ninguna vía: les crea vías de EJEMPLO (Poxilá 7, Cancún 2, Palenque 1, "
             "Progreso 2 y Chetumal 1) para que su patio aparezca. No es la distribución real de los patios: cambia los largos y "
             "nombres, o quita las vías, cuando tengas los datos de operación. No toca las terminales que ya tienen vías.")
def vias_tren_maya(con, u, d):
    est = {r["codigo"]: r["id"] for r in con.execute("SELECT id, codigo FROM estacion")}
    cli = {r["codigo"]: r["id"] for r in con.execute("SELECT id, codigo FROM cliente")}
    con_vias = {r["estacion_id"] for r in con.execute("SELECT DISTINCT estacion_id FROM via")}
    nuevas, faltan, ya = {}, [], []
    for e, cod, nom, tipo, largo, c in VIAS_EJEMPLO_TM:
        if e not in est:
            if e not in faltan:
                faltan.append(e)
            continue
        if est[e] in con_vias:
            if e not in ya:
                ya.append(e)
            continue
        insertar(con, "via", {"estacion_id": est[e], "codigo": cod, "nombre": nom + " (ejemplo)", "tipo": tipo,
                              "longitud_m": largo, "cliente_id": cli.get(c)})
        nuevas[e] = nuevas.get(e, 0) + 1
    if not nuevas:
        raise ReglaError("No hay terminales sin vías: no se agregó nada." + (f" Ya tienen vías: {', '.join(ya)}." if ya else "")
                         + (f" Faltan las terminales {', '.join(faltan)}: cárgalas en «Tramos»." if faltan else ""), 400)
    mensaje = f"Se agregaron {sum(nuevas.values())} vías de ejemplo: " + ", ".join(f"{e} {n}" for e, n in nuevas.items()) + "."
    if ya:
        mensaje += f" Ya tenían vías y no se tocaron: {', '.join(ya)}."
    if faltan:
        mensaje += f" Faltan las terminales {', '.join(faltan)}: cárgalas en «Tramos»."
    return {"mensaje": mensaje + " Revisa largos y nombres con el área de operación."}

@accion("catalogos", "distancia__tren_maya", "Cargar distancias entre terminales de Tren Maya", "maestros",
        nota="Agrega las distancias entre terminales vecinas (Poxilá – Progreso, Poxilá – Cancún, Poxilá – Palenque, Cancún – Chetumal "
             "y Palenque – Chetumal). Solo Poxilá – Progreso es un dato publicado; las demás son aproximadas y deben confirmarse. "
             "No cambia las que ya estén capturadas.")
def distancias_tren_maya(con, u, d):
    est = {r["codigo"]: r["id"] for r in con.execute("SELECT id, codigo FROM estacion")}
    nuevas, omitidas = [], []
    for a, b, km, nota in DISTANCIAS_TM:
        par = f"{a}–{b}"
        if a not in est or b not in est:
            omitidas.append(par + " (falta la terminal)")
        elif con.execute("SELECT 1 FROM distancia WHERE (origen_id=? AND destino_id=?) OR (origen_id=? AND destino_id=?)",
                         (est[a], est[b], est[b], est[a])).fetchone():
            omitidas.append(par)
        else:
            insertar(con, "distancia", {"origen_id": est[a], "destino_id": est[b], "km": km, "nota": nota})
            nuevas.append(par)
    mensaje = f"Se agregaron {len(nuevas)} distancias."
    return {"mensaje": mensaje + (f" No se tocaron: {', '.join(omitidas)}." if omitidas else "")}
