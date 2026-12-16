"""Base de datos (SQLite en este prototipo). Todos los datos de demostración son FICTICIOS."""
import hashlib, os, secrets, sqlite3
from datetime import datetime, timedelta, timezone
from .nucleo import ahora, registrar, insertar

ESQUEMA = """
CREATE TABLE usuario(id INTEGER PRIMARY KEY, nombre TEXT UNIQUE NOT NULL, rol TEXT NOT NULL,
  activo INTEGER NOT NULL DEFAULT 1, sal BLOB NOT NULL, hash BLOB NOT NULL);
CREATE TABLE bitacora(id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, usuario TEXT NOT NULL, accion TEXT NOT NULL,
  detalle TEXT NOT NULL, hash_previo TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE parametro(id INTEGER PRIMARY KEY, clave TEXT UNIQUE NOT NULL, valor TEXT NOT NULL);

-- catálogos
CREATE TABLE estacion(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL, estado TEXT,
  pais TEXT DEFAULT 'MX', fsac TEXT, splc TEXT, cp TEXT, intercambio INTEGER NOT NULL DEFAULT 0);
CREATE TABLE cliente(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL, cif TEXT,
  direccion TEXT, ciudad TEXT, estado TEXT, cp TEXT, pais TEXT DEFAULT 'MX', credito_detenido INTEGER NOT NULL DEFAULT 0);
CREATE TABLE sinonimo(id INTEGER PRIMARY KEY, texto TEXT UNIQUE NOT NULL, cliente_id INTEGER NOT NULL REFERENCES cliente(id));
CREATE TABLE via(id INTEGER PRIMARY KEY, estacion_id INTEGER NOT NULL REFERENCES estacion(id), codigo TEXT NOT NULL,
  nombre TEXT NOT NULL, tipo TEXT NOT NULL, longitud_m REAL NOT NULL CHECK(longitud_m>0),
  cliente_id INTEGER REFERENCES cliente(id), UNIQUE(estacion_id,codigo));
CREATE TABLE ferrocarril(id INTEGER PRIMARY KEY, scac TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL,
  socio_edi INTEGER NOT NULL DEFAULT 0, envia_997 INTEGER NOT NULL DEFAULT 1);
CREATE TABLE mercancia(id INTEGER PRIMARY KEY, stcc TEXT UNIQUE NOT NULL, descripcion TEXT NOT NULL,
  peligrosa INTEGER NOT NULL DEFAULT 0);
CREATE TABLE cargo(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, descripcion TEXT NOT NULL,
  importe REAL NOT NULL DEFAULT 0);
CREATE TABLE demora_regla(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, cliente_id INTEGER REFERENCES cliente(id),
  dias_libres INTEGER NOT NULL, tarifa_dia REAL NOT NULL);
CREATE TABLE tipo_retencion(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL,
  impide_salida INTEGER NOT NULL DEFAULT 1);
CREATE TABLE condicion_envio(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, titulo TEXT NOT NULL,
  tema TEXT, categoria TEXT);

-- equipo y operación
CREATE TABLE carro(id INTEGER PRIMARY KEY, inicial TEXT NOT NULL, numero TEXT NOT NULL, tipo TEXT NOT NULL,
  tipo_aar TEXT, longitud_m REAL NOT NULL CHECK(longitud_m>0), tara_kg INTEGER, capacidad_kg INTEGER,
  cargado INTEGER NOT NULL DEFAULT 0, mal_orden INTEGER NOT NULL DEFAULT 0, almacenado INTEGER NOT NULL DEFAULT 0,
  restriccion TEXT, inspeccion_pendiente INTEGER NOT NULL DEFAULT 0, en_linea INTEGER NOT NULL DEFAULT 1,
  via_id INTEGER REFERENCES via(id), posicion INTEGER, block_to TEXT, switch_to TEXT, llegada TEXT,
  UNIQUE(inicial,numero));
CREATE TABLE movimiento(id INTEGER PRIMARY KEY, carro_id INTEGER NOT NULL REFERENCES carro(id), tipo TEXT NOT NULL,
  origen_id INTEGER REFERENCES via(id), destino_id INTEGER REFERENCES via(id),
  estado TEXT NOT NULL CHECK(estado IN ('simulado','programado','confirmado','cancelado')),
  cliente_id INTEGER REFERENCES cliente(id), ferrocarril TEXT, nota TEXT, fecha_evento TEXT NOT NULL,
  creado_por TEXT NOT NULL, creado_en TEXT NOT NULL, confirmado_por TEXT, confirmado_en TEXT);
CREATE TABLE tren(id INTEGER PRIMARY KEY, identificacion TEXT NOT NULL, direccion TEXT NOT NULL, ferrocarril TEXT,
  estacion_id INTEGER REFERENCES estacion(id), estado TEXT NOT NULL, eta TEXT, mensaje_id INTEGER, creado_en TEXT NOT NULL);
CREATE TABLE tren_carro(id INTEGER PRIMARY KEY, tren_id INTEGER NOT NULL REFERENCES tren(id), secuencia INTEGER NOT NULL,
  inicial TEXT NOT NULL, numero TEXT NOT NULL, tipo_aar TEXT, cargado INTEGER NOT NULL DEFAULT 0, stcc TEXT,
  guia_numero TEXT, consignatario TEXT, UNIQUE(tren_id,inicial,numero));
CREATE TABLE retencion(id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, carro_id INTEGER REFERENCES carro(id),
  unidad_id INTEGER, motivo TEXT NOT NULL, creada_en TEXT NOT NULL, liberada_en TEXT, liberada_por TEXT, nota TEXT);

-- comercial
CREATE TABLE guia(id INTEGER PRIMARY KEY, numero TEXT NOT NULL, fecha TEXT NOT NULL, estado TEXT NOT NULL,
  origen_captura TEXT NOT NULL, inicial TEXT NOT NULL, numero_carro TEXT NOT NULL, cargado INTEGER NOT NULL DEFAULT 1,
  remitente_id INTEGER REFERENCES cliente(id), consignatario_id INTEGER REFERENCES cliente(id),
  pagador_id INTEGER REFERENCES cliente(id), origen_id INTEGER REFERENCES estacion(id),
  destino_id INTEGER REFERENCES estacion(id), stcc TEXT, peso_kg INTEGER, unidades INTEGER DEFAULT 1, sello TEXT,
  pago TEXT DEFAULT 'PP', ruta TEXT, block_to TEXT, switch_to TEXT, referencia TEXT, errores TEXT, creado_en TEXT NOT NULL);
CREATE TABLE patron(id INTEGER PRIMARY KEY, nombre TEXT UNIQUE NOT NULL, datos TEXT NOT NULL, usos INTEGER NOT NULL DEFAULT 0);
CREATE TABLE pedido(id INTEGER PRIMARY KEY, cliente_id INTEGER NOT NULL REFERENCES cliente(id), tipo TEXT NOT NULL,
  cantidad INTEGER NOT NULL CHECK(cantidad>0), stcc TEXT, fecha_requerida TEXT NOT NULL, estado TEXT NOT NULL, creado_en TEXT NOT NULL);
CREATE TABLE pedido_carro(id INTEGER PRIMARY KEY, pedido_id INTEGER NOT NULL REFERENCES pedido(id),
  carro_id INTEGER NOT NULL REFERENCES carro(id), UNIQUE(pedido_id,carro_id));
CREATE TABLE regla(id INTEGER PRIMARY KEY, tabla TEXT NOT NULL, orden INTEGER NOT NULL, descripcion TEXT NOT NULL,
  activa INTEGER NOT NULL DEFAULT 1, criterios TEXT NOT NULL, aplicar TEXT NOT NULL, usos INTEGER NOT NULL DEFAULT 0);
CREATE TABLE cargo_aplicado(id INTEGER PRIMARY KEY, codigo TEXT NOT NULL, carro_id INTEGER REFERENCES carro(id),
  cliente_id INTEGER REFERENCES cliente(id), importe REAL NOT NULL, fecha TEXT NOT NULL, origen TEXT NOT NULL);
CREATE TABLE tarifa(id INTEGER PRIMARY KEY, referencia TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
  scac TEXT NOT NULL, desde TEXT NOT NULL, hasta TEXT NOT NULL, origen_id INTEGER REFERENCES estacion(id),
  destino_id INTEGER REFERENCES estacion(id), stcc_desde TEXT NOT NULL, stcc_hasta TEXT NOT NULL, condicion TEXT,
  condicion_valor TEXT, importe REAL NOT NULL, moneda TEXT NOT NULL, unidad TEXT NOT NULL, ruta TEXT, estado TEXT NOT NULL,
  UNIQUE(referencia,revision));

-- intermodal
CREATE TABLE unidad(id INTEGER PRIMARY KEY, inicial TEXT NOT NULL, numero TEXT NOT NULL, clase TEXT NOT NULL,
  cargado INTEGER NOT NULL DEFAULT 0, estado TEXT NOT NULL, estacion_id INTEGER REFERENCES estacion(id), lugar TEXT,
  carro_id INTEGER REFERENCES carro(id), chasis TEXT, sello TEXT, remitente TEXT, consignatario TEXT, origen TEXT,
  destino TEXT, stcc TEXT, ruta TEXT, plan TEXT, UNIQUE(inicial,numero));
CREATE TABLE unidad_evento(id INTEGER PRIMARY KEY, unidad_id INTEGER NOT NULL REFERENCES unidad(id), tipo TEXT NOT NULL,
  detalle TEXT, fecha TEXT NOT NULL, usuario TEXT NOT NULL);

-- EDI y utilerías
CREATE TABLE mensaje_edi(id INTEGER PRIMARY KEY, direccion TEXT NOT NULL, emisor TEXT, receptor TEXT, control TEXT,
  grupo TEXT, tipos TEXT, estado TEXT NOT NULL, acusado INTEGER NOT NULL DEFAULT 0, original TEXT NOT NULL,
  resultado TEXT NOT NULL, usuario TEXT NOT NULL, fecha TEXT NOT NULL);
CREATE TABLE borrado(id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, usuario TEXT NOT NULL, que TEXT NOT NULL, motivo TEXT NOT NULL,
  datos TEXT NOT NULL);
"""

def conectar(ruta=None):
    con = sqlite3.connect(ruta or os.environ.get("FERRO_DB", "ferro2.db"), timeout=15,
                          check_same_thread=False, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

ITERACIONES = 600_000

def hash_clave(clave, sal):
    # PBKDF2 existe en cualquier Python; scrypt falta en el que trae macOS
    return hashlib.pbkdf2_hmac("sha256", clave.encode(), sal, ITERACIONES)

def crear_usuario(con, nombre, rol, clave):
    sal = secrets.token_bytes(16)
    return insertar(con, "usuario", {"nombre": nombre, "rol": rol, "sal": sal, "hash": hash_clave(clave, sal)})

USUARIOS_DEMO = [("consulta", "consulta"), ("mesa", "mesa_carros"), ("patio", "jefe_patio"), ("edi", "edi"),
                 ("rampa", "rampa"), ("comercial", "comercial"), ("admin", "admin")]

# Tablas agregadas después: se crean también sobre una base que ya existía, sin tocar lo capturado
ESQUEMA_PERSONAL = """
CREATE TABLE IF NOT EXISTS persona(id INTEGER PRIMARY KEY, numero TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL,
  puesto TEXT NOT NULL, activo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS habilitacion(id INTEGER PRIMARY KEY, persona_id INTEGER NOT NULL REFERENCES persona(id),
  nombre TEXT NOT NULL, vence TEXT NOT NULL, registrada_por TEXT NOT NULL, registrada_en TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS descanso(id INTEGER PRIMARY KEY, persona_id INTEGER NOT NULL REFERENCES persona(id),
  desde TEXT NOT NULL, hasta TEXT NOT NULL, registrado_por TEXT NOT NULL, anulado_motivo TEXT);
CREATE TABLE IF NOT EXISTS tripulacion(id INTEGER PRIMARY KEY, tren_id INTEGER NOT NULL REFERENCES tren(id),
  persona_id INTEGER NOT NULL REFERENCES persona(id), funcion TEXT NOT NULL, asignada_por TEXT NOT NULL,
  asignada_en TEXT NOT NULL, retirada_en TEXT, retirada_motivo TEXT);
"""

def preparar_personal(con):
    nueva = not con.execute("SELECT 1 FROM sqlite_master WHERE name='persona'").fetchone()
    con.executescript(ESQUEMA_PERSONAL)
    if not nueva:
        return
    hoy = datetime.now()
    dia = lambda n: (hoy + timedelta(days=n)).strftime("%Y-%m-%d")
    hora = lambda n: (hoy + timedelta(hours=n)).strftime("%Y-%m-%dT%H:%M")
    con.execute("BEGIN")
    for numero, puesto, vence in [("D001", "Maquinista", 300), ("D002", "Conductor", 300), ("D003", "Garrotero", 20),
                                  ("D004", "Maquinista", -15), ("D005", "Conductor", 200), ("D006", "Garrotero", 250)]:
        pid = insertar(con, "persona", {"numero": numero, "nombre": f"PERSONA DEMO {numero[-1]}", "puesto": puesto})
        insertar(con, "habilitacion", {"persona_id": pid, "nombre": "Habilitación de ejemplo", "vence": dia(vence),
                                       "registrada_por": "sistema", "registrada_en": ahora()})
        if numero == "D005":
            insertar(con, "descanso", {"persona_id": pid, "desde": hora(-2), "hasta": hora(10), "registrado_por": "sistema"})
    con.execute("COMMIT")

# Red y terminales (agregado después): tramos de vía, tipo y ubicación de estaciones, datos fiscales y sector de clientes
ESQUEMA_RED = """
CREATE TABLE IF NOT EXISTS tramo(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL,
  origen TEXT, destino TEXT, km_inicio REAL, km_fin REAL, carga INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS distancia(id INTEGER PRIMARY KEY, origen_id INTEGER NOT NULL REFERENCES estacion(id),
  destino_id INTEGER NOT NULL REFERENCES estacion(id), km REAL NOT NULL CHECK(km>0), nota TEXT, UNIQUE(origen_id,destino_id));
CREATE TABLE IF NOT EXISTS inspeccion(id INTEGER PRIMARY KEY, carro_id INTEGER NOT NULL REFERENCES carro(id), tipo TEXT NOT NULL,
  resultado TEXT NOT NULL, puntos TEXT NOT NULL, nota TEXT, via_id INTEGER REFERENCES via(id), creada_por TEXT NOT NULL, creada_en TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inspeccion_foto(id INTEGER PRIMARY KEY, inspeccion_id INTEGER NOT NULL REFERENCES inspeccion(id),
  tipo TEXT NOT NULL, datos BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS bascula(id INTEGER PRIMARY KEY, codigo TEXT NOT NULL UNIQUE, nombre TEXT NOT NULL,
  estacion_id INTEGER REFERENCES estacion(id), capacidad_kg INTEGER, ultima_calibracion TEXT, proxima_calibracion TEXT,
  certificado TEXT, activa INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS pesaje(id INTEGER PRIMARY KEY, folio TEXT NOT NULL UNIQUE, carro_id INTEGER NOT NULL REFERENCES carro(id),
  bascula_id INTEGER NOT NULL REFERENCES bascula(id), bruto_kg INTEGER NOT NULL, tara_kg INTEGER NOT NULL, neto_kg INTEGER NOT NULL,
  limite_kg INTEGER, sobrepeso_kg INTEGER NOT NULL DEFAULT 0, guia_numero TEXT, peso_documentado_kg INTEGER, diferencia_kg INTEGER,
  resultado TEXT NOT NULL, valido INTEGER NOT NULL, observaciones TEXT, segundo INTEGER NOT NULL DEFAULT 0, via_id INTEGER REFERENCES via(id),
  nota TEXT, creado_por TEXT NOT NULL, creado_en TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pizarra(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, estacion_id INTEGER REFERENCES estacion(id),
  paneles TEXT NOT NULL, por_pantalla INTEGER NOT NULL DEFAULT 4, rotacion_seg INTEGER NOT NULL DEFAULT 20, texto TEXT NOT NULL DEFAULT 'grande',
  resolucion TEXT NOT NULL DEFAULT 'auto', actualizar_seg INTEGER NOT NULL DEFAULT 60, tema TEXT NOT NULL DEFAULT 'institucional',
  activa INTEGER NOT NULL DEFAULT 1, creada_por TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS modelo_carro(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, tipo TEXT NOT NULL, nombre TEXT NOT NULL,
  tipo_aar TEXT, longitud_m REAL, ancho_m REAL, alto_m REAL, tara_kg INTEGER, capacidad_kg INTEGER, datos TEXT NOT NULL DEFAULT '{}',
  fuente TEXT, nota TEXT, activo INTEGER NOT NULL DEFAULT 1, creado_por TEXT, creado_en TEXT);
CREATE TABLE IF NOT EXISTS tren_parada(id INTEGER PRIMARY KEY, tren_id INTEGER NOT NULL REFERENCES tren(id), orden INTEGER NOT NULL,
  estacion_id INTEGER NOT NULL REFERENCES estacion(id), llegada_prog TEXT, salida_prog TEXT, llegada_real TEXT, salida_real TEXT,
  registrado_por TEXT, UNIQUE(tren_id, orden));
CREATE TABLE IF NOT EXISTS sesion(huella TEXT PRIMARY KEY, usuario TEXT NOT NULL, creada REAL NOT NULL, expira REAL NOT NULL,
  practica INTEGER NOT NULL DEFAULT 0, remoto INTEGER NOT NULL DEFAULT 0, ultimo_uso REAL);
CREATE INDEX IF NOT EXISTS sesion_usuario ON sesion(usuario);
CREATE TABLE IF NOT EXISTS locomotora(id INTEGER PRIMARY KEY, inicial TEXT NOT NULL, numero TEXT NOT NULL, modelo TEXT,
  potencia_hp INTEGER, peso_kg INTEGER, longitud_m REAL, estacion_id INTEGER REFERENCES estacion(id),
  estado TEXT NOT NULL DEFAULT 'servicio', nota TEXT, creada_en TEXT NOT NULL, UNIQUE(inicial, numero));
CREATE TABLE IF NOT EXISTS tren_locomotora(id INTEGER PRIMARY KEY, tren_id INTEGER NOT NULL REFERENCES tren(id),
  locomotora_id INTEGER NOT NULL REFERENCES locomotora(id), secuencia INTEGER NOT NULL, papel TEXT NOT NULL, asignada_en TEXT NOT NULL,
  UNIQUE(tren_id, locomotora_id));
CREATE TABLE IF NOT EXISTS doc_plantilla(id INTEGER PRIMARY KEY, codigo TEXT NOT NULL, nombre TEXT NOT NULL, campos TEXT NOT NULL,
  version INTEGER NOT NULL, activa INTEGER NOT NULL DEFAULT 1, creada_por TEXT NOT NULL, creada_en TEXT NOT NULL, UNIQUE(codigo, version));
CREATE TABLE IF NOT EXISTS documento(id INTEGER PRIMARY KEY, folio TEXT NOT NULL UNIQUE, plantilla TEXT NOT NULL, plantilla_nombre TEXT NOT NULL,
  plantilla_version INTEGER NOT NULL, campos TEXT NOT NULL, titulo TEXT NOT NULL, referencia TEXT, estado TEXT NOT NULL, version INTEGER NOT NULL,
  datos TEXT NOT NULL, creado_por TEXT NOT NULL, creado_en TEXT NOT NULL, emitido_por TEXT, emitido_en TEXT, actualizado_en TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documento_version(id INTEGER PRIMARY KEY, documento_id INTEGER NOT NULL REFERENCES documento(id), version INTEGER NOT NULL,
  datos TEXT NOT NULL, estado TEXT NOT NULL, cambio_por TEXT NOT NULL, cambio_en TEXT NOT NULL, motivo TEXT, UNIQUE(documento_id, version));
CREATE TABLE IF NOT EXISTS documento_firma(id INTEGER PRIMARY KEY, documento_id INTEGER NOT NULL REFERENCES documento(id), version INTEGER NOT NULL,
  nombre TEXT NOT NULL, puesto TEXT, firmado_en TEXT NOT NULL, nota TEXT);
"""
COLUMNAS_RED = {
    "estacion": [("tipo", "TEXT NOT NULL DEFAULT 'estacion'"), ("tramo_id", "INTEGER REFERENCES tramo(id)"), ("km", "REAL"),
                 ("municipio", "TEXT"), ("especialidad", "TEXT"), ("activa", "INTEGER NOT NULL DEFAULT 1")],
    "cliente": [("rfc", "TEXT"), ("sector", "TEXT"), ("contacto", "TEXT"), ("telefono", "TEXT"), ("correo", "TEXT")],
    "mensaje_edi": [("operativo", "TEXT"), ("autorizado_por", "TEXT"), ("autorizado_en", "TEXT"), ("enviado_por", "TEXT"),
                    ("enviado_en", "TEXT"), ("canal", "TEXT"), ("conciliado_por", "TEXT"), ("conciliado_en", "TEXT"),
                    ("conciliacion_nota", "TEXT"), ("deriva_de", "INTEGER REFERENCES mensaje_edi(id)"), ("motivo", "TEXT")],
    "tren": [("recibido_en", "TEXT"), ("despachado_en", "TEXT")],
    "carro": [("modelo_id", "INTEGER REFERENCES modelo_carro(id)")],
    "usuario": [("mfa_secreto", "TEXT"), ("mfa_pendiente", "TEXT"), ("mfa_ultimo", "INTEGER"), ("mfa_respaldo", "TEXT")],
    "mercancia": [("onu", "TEXT"), ("nombre_envio", "TEXT"), ("clase", "TEXT"), ("riesgo_secundario", "TEXT"),
                  ("grupo_embalaje", "TEXT"), ("gre", "TEXT")],
}
# Datos ONU de las mercancías peligrosas de demostración (públicos: número ONU, clase, grupo y guía GRE)
PELIGROSAS_DEMO = {
    "4900001": ("1203", "GASOLINA", "3", None, "II", "128"),
    "4900002": ("1202", "COMBUSTIBLE DIÉSEL", "3", None, "III", "128"),
    "4900003": ("1075", "GASES DE PETRÓLEO LICUADOS", "2.1", None, None, "115"),
    "4900004": ("2014", "PERÓXIDO DE HIDRÓGENO EN SOLUCIÓN ACUOSA", "5.1", "8", "II", "140"),
}

def preparar_red(con):
    con.executescript(ESQUEMA_RED)
    for tabla, columnas in COLUMNAS_RED.items():
        hay = {r["name"] for r in con.execute(f"PRAGMA table_info({tabla})")}
        for nombre, tipo in columnas:
            if nombre not in hay:
                con.execute(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}")
                if (tabla, nombre) == ("estacion", "tipo"):      # base anterior: los intercambios ya se conocían
                    con.execute("UPDATE estacion SET tipo='conexion' WHERE intercambio=1")
                if (tabla, nombre) == ("mercancia", "gre"):      # base anterior: completa el combustible de demostración
                    onu, envio, clase, sec, grupo, gre = PELIGROSAS_DEMO["4900001"]
                    con.execute("""UPDATE mercancia SET onu=?, nombre_envio=?, clase=?, riesgo_secundario=?, grupo_embalaje=?, gre=?
                                   WHERE stcc='4900001' AND descripcion='COMBUSTIBLE (DEMO)' AND peligrosa=1""",
                                (onu, envio, clase, sec, grupo, gre))
    if not con.execute("SELECT 1 FROM pizarra").fetchone():        # una pizarra general para empezar
        from .pizarras import PANELES
        import json as _json
        con.execute("INSERT INTO pizarra(nombre, paneles, creada_por) VALUES ('Operación general', ?, 'sistema')", (_json.dumps(list(PANELES)),))
        con.execute("""INSERT INTO pizarra(nombre, paneles, por_pantalla, creada_por)
                       VALUES ('Trenes e intercambios', ?, 3, 'sistema')""",
                    (_json.dumps(["trenes_programados", "trenes_pendientes", "trenes_recibidos", "intercambios", "edi", "alertas"]),))
    from .modelos_carro import sembrar                              # modelos de referencia de los materiales de capacitación
    sembrar(con)

def inicializar(con, clave_demo):
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='usuario'").fetchone():
        preparar_personal(con)
        preparar_red(con)
        return False
    con.executescript(ESQUEMA)
    preparar_red(con)               # la red de Tren Maya forma parte de los datos de inicio
    con.execute("BEGIN")
    for nombre, rol in USUARIOS_DEMO:
        crear_usuario(con, nombre, rol, clave_demo)
    sembrar(con)
    registrar(con, "sistema", "datos_demo", {"nota": "datos ficticios sobre la red de Tren Maya"})
    con.execute("COMMIT")
    preparar_personal(con)
    return True

ORDEN_TERMINALES = ["POX", "PRG", "CUN", "PAL", "CTM"]      # Poxilá primero: es la que abre la vista gráfica

def sembrar(con):
    from .red_tren_maya import DEMO_TERMINAL, DISTANCIAS_TM, TERMINALES_TM, TRAMOS_TM
    for k, v in {"ferrocarril_scac": "FDEM", "ferrocarril_nombre": "Gestión de carga · prototipo", "moneda": "MXN"}.items():
        insertar(con, "parametro", {"clave": k, "valor": v})
    tramo = {}
    for codigo, nombre, origen, destino, km0, km1, carga in TRAMOS_TM:
        tramo[codigo] = insertar(con, "tramo", {"codigo": codigo, "nombre": nombre, "origen": origen, "destino": destino,
                                                "km_inicio": km0, "km_fin": km1, "carga": carga})
    est = {}
    datos = {t[0]: t for t in TERMINALES_TM}
    for cod in ORDEN_TERMINALES:
        _, nom, tipo, tr, municipio, edo, especialidad, ic = datos[cod]
        cp, fsac, splc = DEMO_TERMINAL[cod]
        est[cod] = insertar(con, "estacion", {"codigo": cod, "nombre": nom, "tipo": tipo, "tramo_id": tramo[tr], "municipio": municipio,
                                              "estado": edo, "pais": "MX", "especialidad": especialidad, "fsac": fsac, "splc": splc,
                                              "cp": cp, "intercambio": ic, "activa": 1})
    for a, b, km, nota in DISTANCIAS_TM:
        insertar(con, "distancia", {"origen_id": est[a], "destino_id": est[b], "km": km, "nota": nota})
    hoy_ = datetime.now(timezone.utc).date()
    insertar(con, "bascula", {"codigo": "BAS-POX-1", "nombre": "Báscula de vía Poxilá (DEMO)", "estacion_id": est["POX"], "capacidad_kg": 150000,
        "ultima_calibracion": (hoy_ - timedelta(days=60)).isoformat(), "proxima_calibracion": (hoy_ + timedelta(days=120)).isoformat(),
        "certificado": "DEMO-0001 (ficticio)", "activa": 1})
    for n, cod in (("2001", "POX"), ("2002", "POX"), ("2003", "CUN")):      # locomotoras ficticias de demostración
        insertar(con, "locomotora", {"inicial": "FDEM", "numero": n, "modelo": "DEMO (ficticia)", "potencia_hp": 4400, "peso_kg": 190000,
                                     "longitud_m": 22.3, "estacion_id": est[cod], "estado": "servicio", "creada_en": ahora()})
    cli = {}
    for cod, nom, cif, cd, edo, cp, sector, cred in [
            ("CEM", "CEMENTOS DEMO", "0000000000001", "MERIDA", "YU", "97000", "construccion", 0),
            ("GRA", "GRANOS DEMO", "0000000000002", "CANCUN", "QR", "77500", "agroindustria", 0),
            ("COM", "COMBUSTIBLES DEMO", "0000000000003", "PROGRESO", "YU", "97320", "combustibles", 0),
            ("MOR", "COMERCIAL DEMO CON ADEUDO", "0000000000004", "MERIDA", "YU", "97000", "comercio", 1)]:
        cli[cod] = insertar(con, "cliente", {"codigo": cod, "nombre": nom, "cif": cif, "direccion": "CALLE DEMO 1", "ciudad": cd,
                                             "estado": edo, "cp": cp, "sector": sector, "credito_detenido": cred})
    insertar(con, "sinonimo", {"texto": "CEMENTOS DEMO SA", "cliente_id": cli["CEM"]})
    vias = {}
    for e, cod, nom, tipo, largo, c in [("POX", "R1", "Recepción 1", "recepcion", 220, None), ("POX", "R2", "Recepción 2", "recepcion", 220, None),
            ("POX", "C1", "Clasificación 1", "clasificacion", 180, None), ("POX", "C2", "Clasificación 2", "clasificacion", 180, None),
            ("POX", "CD", "Carga Cementos Demo", "cliente", 120, "CEM"), ("POX", "T1", "Taller", "taller", 80, None),
            ("POX", "RMP", "Rampa intermodal", "rampa", 150, None), ("CUN", "P1", "Recepción Cancún", "recepcion", 250, None),
            ("CUN", "IND", "Espuela Granos Demo", "cliente", 120, "GRA"), ("PAL", "IC", "Intercambio con Línea FA", "intercambio", 400, None),
            ("PRG", "PR1", "Recepción Progreso", "recepcion", 300, None), ("PRG", "CMB", "Descarga de combustibles", "combustible", 240, None),
            ("CTM", "CH1", "Recepción Chetumal", "recepcion", 250, None)]:
        vias[cod] = insertar(con, "via", {"estacion_id": est[e], "codigo": cod, "nombre": nom, "tipo": tipo,
                                          "longitud_m": largo, "cliente_id": cli.get(c)})
    for s, n, socio in [("FDEM", "Tren Maya · carga (prototipo)", 0), ("SOCD", "Ferrocarril socio de demostración", 1)]:
        insertar(con, "ferrocarril", {"scac": s, "nombre": n, "socio_edi": socio})
    for stcc, d, p in [("9900001", "CEMENTO (DEMO)", 0), ("9900002", "GRANO (DEMO)", 0), ("4900001", "COMBUSTIBLE (DEMO)", 1),
                       ("9900003", "MERCANCIA GENERAL (DEMO)", 0), ("4900002", "DIESEL (DEMO)", 1), ("4900003", "GAS LP (DEMO)", 1),
                       ("4900004", "PEROXIDO DE HIDROGENO (DEMO)", 1)]:
        datos = {"stcc": stcc, "descripcion": d, "peligrosa": p}
        if stcc in PELIGROSAS_DEMO:
            datos.update(zip(("onu", "nombre_envio", "clase", "riesgo_secundario", "grupo_embalaje", "gre"), PELIGROSAS_DEMO[stcc]))
        insertar(con, "mercancia", datos)
    for cod, d, imp in [("MANIOBRA", "Maniobra especial (valor de ejemplo)", 1500), ("PESAJE", "Pesaje (valor de ejemplo)", 600)]:
        insertar(con, "cargo", {"codigo": cod, "descripcion": d, "importe": imp})
    insertar(con, "demora_regla", {"codigo": "GENERAL", "cliente_id": None, "dias_libres": 2, "tarifa_dia": 1000})
    for cod, nom, imp in [("credito", "Crédito detenido", 1), ("peligroso", "Material peligroso por revisar", 1),
            ("aduana", "Aduana", 1), ("mal_orden", "Mal orden", 1), ("peso", "Exceso de peso", 1), ("embargo", "Embargo o restricción", 1),
            ("sin_guia", "Carro cargado sin guía", 1), ("edi", "EDI incompleto o inválido", 0), ("cliente", "Instrucción del cliente", 0),
            ("rampa", "Falta documentación para rampa", 1)]:
        insertar(con, "tipo_retencion", {"codigo": cod, "nombre": nom, "impide_salida": imp})
    tipos = [("tolva", "C113", 18.0, 24000, 100000), ("tanque", "T108", 17.0, 29000, 90000), ("plataforma", "F483", 27.0, 30000, 90000),
             ("furgon", "A606", 19.0, 32000, 95000), ("gondola", "G313", 16.0, 26000, 100000)]
    plan = [("R1", 7), ("R2", 4), ("C1", 5), ("C2", 3), ("CD", 2), ("T1", 2), ("P1", 3), ("RMP", 2)]
    n = 0
    stcc_de = {"tolva": "9900001", "tanque": "4900001", "plataforma": "9900003", "furgon": "9900002", "gondola": "9900003"}
    for cod, cuantos in plan:
        for pos in range(1, cuantos + 1):
            tipo, aar, largo, tara, cap = tipos[2] if cod == "RMP" else tipos[n % 5]
            cargado = 0 if cod == "RMP" else int(n % 3 != 0)
            llegada = (datetime.now(timezone.utc) - timedelta(days=(n % 6) if cod != "CD" else 6)).isoformat(timespec="seconds")
            insertar(con, "carro", {"inicial": "DEMO", "numero": str(1001 + n), "tipo": tipo, "tipo_aar": aar, "longitud_m": largo,
                "tara_kg": tara, "capacidad_kg": cap, "cargado": cargado, "mal_orden": int(cod == "T1"),
                "restriccion": "No humpear" if n == 9 else None, "inspeccion_pendiente": int(n % 7 == 3),
                "via_id": vias[cod], "posicion": pos, "llegada": llegada})
            if cod == "CD":      # colocados hace 5 días: sirven para ver el cálculo de demora
                puesto = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat(timespec="seconds")
                insertar(con, "movimiento", {"carro_id": con.execute("SELECT MAX(id) FROM carro").fetchone()[0], "tipo": "colocacion",
                    "destino_id": vias[cod], "estado": "confirmado", "cliente_id": cli["CEM"], "fecha_evento": puesto,
                    "creado_por": "sistema", "creado_en": puesto, "confirmado_por": "sistema", "confirmado_en": puesto})
            if cargado:
                destino = est["CUN"]
                insertar(con, "guia", {"numero": str(100001 + n), "fecha": llegada[:10], "estado": "activa", "origen_captura": "manual",
                    "inicial": "DEMO", "numero_carro": str(1001 + n), "cargado": 1, "remitente_id": cli["CEM"], "consignatario_id": cli["GRA"],
                    "pagador_id": cli["CEM"], "origen_id": est["POX"], "destino_id": destino, "stcc": stcc_de[tipo], "peso_kg": 60000,
                    "unidades": 1, "pago": "PP", "ruta": "FDEM", "creado_en": llegada})
            n += 1
    for u, ini, num, clase, lugar, car in [(1, "DEMU", "200001", "contenedor", "A-01", 1), (2, "DEMU", "200002", "contenedor", "A-02", 1),
                                        (3, "DEMT", "300001", "remolque", "B-01", 0)]:
        insertar(con, "unidad", {"inicial": ini, "numero": num, "clase": clase, "cargado": car, "estado": "en_tierra",
            "estacion_id": est["POX"], "lugar": lugar, "remitente": "CEMENTOS DEMO", "consignatario": "GRANOS DEMO",
            "origen": "MERIDA YU", "destino": "CANCUN QR", "stcc": "9900003", "ruta": "FDEM", "plan": "COFC" if clase == "contenedor" else "TOFC"})
    for tabla, orden, desc, crit, apl in [
        ("edi_entrante", 10, "Cemento de demostración: entregar en CUN", '{"stcc_prefijo":"9900001"}', '{"block_to":"CUN","switch_to":"R2"}'),
        ("intercambio", 10, "Material peligroso: retener a revisión", '{"stcc_prefijo":"49"}', '{"retencion":"peligroso"}'),
        ("movimiento", 10, "Entrada a taller: marcar inspección", '{"tipo_via":"taller"}', '{"inspeccion":1}')]:
        insertar(con, "regla", {"tabla": tabla, "orden": orden, "descripcion": desc, "criterios": crit, "aplicar": apl})
