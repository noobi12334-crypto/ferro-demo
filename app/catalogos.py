"""Catálogos maestros: alta, cambio, baja con bitácora e importación desde CSV."""
import csv, io, sqlite3
from .nucleo import C, ReglaError, accion, actualizar, anotar_borrado, insertar, una, vista

SI_NO = "casilla"
TIPOS_VIA = [("recepcion", "Recepción"), ("clasificacion", "Clasificación"), ("carga", "Carga y descarga"), ("cliente", "Espuela de cliente"),
             ("taller", "Taller"), ("rampa", "Rampa intermodal"), ("intercambio", "Intercambio"), ("principal", "Vía principal"), ("almacen", "Almacenamiento")]
ID = [C("id", "Registro", "entero", True, valor="oculto")]

CATALOGOS = [
    ("estacion", "Estaciones", [C("codigo", "Código", req=True), C("nombre", "Nombre", req=True), C("estado", "Estado"), C("pais", "País"),
        C("fsac", "FSAC"), C("splc", "SPLC"), C("cp", "Código postal"), C("intercambio", "Punto de intercambio", SI_NO)]),
    ("via", "Vías", [C("estacion_id", "Estación", "entero", True, "estaciones"), C("codigo", "Código", req=True), C("nombre", "Nombre", req=True),
        C("tipo", "Tipo", req=True, opciones=TIPOS_VIA), C("longitud_m", "Longitud (m)", "numero", True),
        C("cliente_id", "Cliente atendido", "entero", opciones="clientes")]),
    ("cliente", "Clientes", [C("codigo", "Código", req=True), C("nombre", "Nombre", req=True), C("cif", "CIF (13)"), C("direccion", "Dirección"),
        C("ciudad", "Ciudad"), C("estado", "Estado"), C("cp", "Código postal"), C("pais", "País"), C("credito_detenido", "Crédito detenido", SI_NO)]),
    ("sinonimo", "Sinónimos de clientes", [C("texto", "Como llega escrito", req=True), C("cliente_id", "Cliente", "entero", True, "clientes")]),
    ("ferrocarril", "Ferrocarriles y socios EDI", [C("scac", "SCAC", req=True), C("nombre", "Nombre", req=True), C("socio_edi", "Socio EDI", SI_NO),
        C("envia_997", "Enviarle 997", SI_NO)]),
    ("mercancia", "Mercancías (STCC)", [C("stcc", "STCC", req=True), C("descripcion", "Descripción", req=True), C("peligrosa", "Peligrosa", SI_NO)]),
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
        if tabla == "cliente" and d.get("cif") and len(d["cif"]) != 13:
            raise ReglaError("El CIF debe tener 13 caracteres.", 400)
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
                elif c["opciones"] == "clientes" or c["opciones"] == "estaciones":
                    t = "cliente" if c["opciones"] == "clientes" else "estacion"
                    x = con.execute(f"SELECT codigo FROM {t} WHERE id=?", (v,)).fetchone()
                    v = x["codigo"] if x else ""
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
            for campo, t in (("cliente_id", "cliente"), ("estacion_id", "estacion")):
                if campo in nombres and r.get(t):
                    x = con.execute(f"SELECT id FROM {t} WHERE codigo=?", (r[t].upper(),)).fetchone()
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
