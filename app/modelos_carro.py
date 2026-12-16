"""Modelos de carro y guía por tipo de unidad de arrastre, para dar de alta y documentar carros con menos captura.

Base: presentaciones de capacitación de la Coordinación General de Operación Ferroviaria de Carga (góndola, tolva,
furgón, plataforma multimodal y carrotanque). Sus medidas y capacidades son DATOS DE REFERENCIA de esos materiales:
la placa y el estencilado de cada carro mandan. Por eso el alta solo sugiere; lo capturado queda en el carro.
"""
import json

from .nucleo import C, ReglaError, accion, actualizar, ahora, filas, fuente, insertar, una, vista

TIPOS = {"furgon": "Furgón", "gondola": "Góndola", "tolva": "Tolva", "tanque": "Carrotanque", "plataforma": "Plataforma"}
REFERENCIA = "Dato de referencia del material de capacitación; verifica la placa y el estencilado del carro."

# Guía por tipo: lo que el personal necesita saber para identificar, cargar, descargar e inspeccionar la unidad.
GUIAS = {
    "gondola": {
        "que_es": "Carro abierto, sin techo, para carga que no necesita protección contra la intemperie: carga seca y "
                  "pesada como chatarra, piedra o arena. Casi siempre tiene piso plano, sin compuertas inferiores.",
        "mercancias": ["Minerales y agregados a granel: carbón, mineral de hierro, piedra caliza, arena, grava y balasto",
                       "Productos siderúrgicos: chatarra, planchones, barras, perfiles y rieles",
                       "Construcción y carga general: madera en bruto, tubos de gran diámetro, bloques de concreto"],
        "variantes": ["Estándar (paredes bajas o medias): carga general, maquinaria, tubos y chatarra",
                      "Paredes altas («bañera»): carbón, madera, minerales o grava; más capacidad de volumen",
                      "Porta bobinas (coil car): fija bobinas de acero para que no se muevan",
                      "Balastera: descarga rápida por compuertas en las paredes laterales"],
        "descarga": ["Grúa con cuchara (granel)", "Electroimán (chatarra y piezas de acero)",
                     "Volteador giratorio (rotary dumper): se gira el carro completo", "Compuertas laterales (balasteras)"],
        "componentes": ["Acoplador tipo E o F", "Freno de mano de volante vertical, horizontal o de palanca",
                        "Aparejo de freno: palancas, varillas y retrancas que llevan la fuerza del cilindro a las zapatas",
                        "Larguero central, largueros laterales y traveseros de acero estructural",
                        "Plato de centro superior bajo el travesero del cuerpo", "Escalerillas de servicio y acceso (AAR / 49 CFR 231)"],
        "inspeccion": ["Piso y paredes sin perforaciones ni deformaciones", "Escalerillas y asideros firmes",
                       "Freno de mano y aparejo completos", "Acopladores y mandíbulas", "Reflejantes y estencilado legibles"],
        "estencilado": ["Número de serie o matrícula y siglas del ferrocarril dueño", "Capacidad, límite de carga y tara",
                        "Extremos A y B, lados derecho (LD) e izquierdo (LI)", "Advertencias según la carga y elementos reflejantes"],
    },
    "tolva": {
        "que_es": "Carro para granel con depósitos inferiores inclinados que llevan el material a las salidas de descarga: "
                  "se carga por arriba y se descarga por abajo.",
        "mercancias": ["Cubierta (con techo y escotillas): granos y cereales, azúcar, fertilizantes, cemento y polvos secos",
                       "Abierta (sin techo): carbón y minerales, balasto, agregados pétreos y materiales de construcción"],
        "variantes": ["Cubierta: protege de lluvia, polvo y humedad", "Abierta: para mercancías que aguantan la intemperie"],
        "descarga": ["Por gravedad: compuertas inferiores hacia fosa, banda o recepción",
                     "Neumática: solo en tolvas preparadas; confirmar equipo y procedimiento autorizado",
                     "Secuencia: inmovilizar → preparar (compatibilidad de recepción) → descargar → asegurar (cerrar salidas)"],
        "componentes": ["Techo y escotillas", "Cuerpo y refuerzos", "Tolvas y compuertas", "Trucks, ejes, ruedas y rodamientos",
                        "Acopladores y mangueras de aire", "Tubería, depósitos, válvulas, cilindro y zapatas de freno"],
        "inspeccion": ["Carrocería sin deformaciones ni filtraciones; tapas y escotillas cerradas, sin fuga de material",
                       "Ruedas, ejes, rodamientos y trucks sin piezas que rocen o arrastren",
                       "Acoplamiento seguro, mangueras y tubería de aire; pruebas de freno aplicables",
                       "Compuertas cerradas y aseguradas; matrícula, límites de carga y reflejantes visibles",
                       "Ante una condición insegura: detener la maniobra si procede, proteger el área y reportar"],
        "estencilado": ["Matrícula y siglas", "Límites de carga y tara", "Reflejantes"],
    },
    "furgon": {
        "que_es": "Carro cerrado (caja) para carga que necesita protección contra la intemperie: productos manufacturados, "
                  "agrícolas o materiales de construcción. Puertas laterales sencillas o dobles según su largo.",
        "mercancias": ["Productos manufacturados y empacados", "Productos agrícolas", "Materiales de construcción",
                       "Con amortiguación: carga frágil o sensible a la vibración (electrónicos, obras de arte)",
                       "Con control de clima (variantes): frutas, carne congelada, animales vivos"],
        "variantes": ["Furgón 50: sin control de temperatura", "Furgón 60: hay variantes con control de clima",
                      "Con sistema cushion: amortiguadores en los extremos para golpes de maniobra (fuerzas buff y draft)"],
        "descarga": ["Por puertas corredizas laterales, con montacargas o manualmente"],
        "componentes": ["Extremos (paredes frontal y posterior)", "Techo de lámina de acero ligeramente curvo",
                        "Puertas corredizas sobre rieles, con cerrojos", "Laterales", "Aparejo de freno", "Escalera al techo",
                        "Trucks", "Caja: larguero central, traveseros y piso", "Acoplador", "Sistema cushion (si lo tiene)"],
        "inspeccion": ["Puertas, rieles y cerrojos completos; sellos colocados", "Techo y laterales sin perforaciones (filtraciones)",
                       "Escaleras y asideros firmes", "Aparejo de freno y mangueras", "Acopladores y amortiguadores cushion"],
        "estencilado": ["Matrícula y siglas", "Capacidad y tara", "Extremos A y B", "Reflejantes"],
    },
    "plataforma": {
        "que_es": "Plataforma sin motor para contenedores y otras cargas; «multimodal» porque el contenedor pasa entre tren, "
                  "camión y barco sin abrirse. La articulada une módulos que comparten trucks en sus uniones.",
        "mercancias": ["Contenedores ISO de 20, 40, 45 y 53 pies", "Remolques (piggy-back)", "Carga general en plataforma ordinaria"],
        "variantes": ["Piggy-back", "De piso deprimido", "Ordinaria", "Articulada de doble estiba (3 o 5 módulos)"],
        "descarga": ["Transferencia de contenedores con grúa o equipo especializado", "Retirar sujeciones antes de levantar"],
        "componentes": ["Plataforma y bastidor de acero de alta resistencia", "Traveseros y largueros", "Dispositivos de sujeción",
                        "Trucks compartidos entre módulos (articulada)", "Dos frenos de mano: extremo A y extremo B",
                        "Válvula sensora de carga (p. ej. tipo SC-1/S-1 o ELX-B): ajusta la presión de freno vacío o cargado"],
        "inspeccion": ["Sujeciones de contenedores colocadas y aseguradas", "Estiba sencilla o doble dentro de lo permitido",
                       "Frenos de mano en ambos extremos", "Brazo de la válvula sensora sin daños", "Trucks y articulaciones"],
        "estencilado": ["Extremos A y B estencilados (el módulo B siempre va junto al C)", "Matrícula, capacidad y tara por módulo"],
    },
    "tanque": {
        "que_es": "Carro de cierre hermético para líquidos, sobre todo derivados de hidrocarburos (diésel, gasolina, turbosina). "
                  "El de referencia es de alta seguridad DOT-117J100W.",
        "mercancias": ["Diésel", "Gasolina", "Turbosina", "Otros líquidos según la especificación del tanque"],
        "variantes": ["DOT-117J100W: no presurizado, con chaqueta térmica, escudo de cabeza completo y prueba a 100 psi"],
        "descarga": ["Por la válvula de descarga inferior (con pin de seguridad, tapón y punto de ruptura)",
                     "Servicio superior: válvulas de alivio de presión y de vacío, descarga de líquido, vapor y entrada de hombre"],
        "componentes": ["Escudo de cabeza completo de ½\" de acero al carbono", "Protección térmica de fibra cerámica ½\"",
                        "Caja de protección de accesorios", "Entrada de hombre de 20\" con 6 pernos y bisagra asistida",
                        "Truck AAR de 100 t; ruedas de 36\", ejes de 6½\" x 9\"", "Acoplador E o F con protección contra separación vertical"],
        "inspeccion": ["Sin fugas en válvulas, entrada de hombre ni descarga inferior", "Pin de seguridad de la palanca colocado",
                       "Tapón inferior puesto", "Portacarteles fijos con el cartel correcto del material",
                       "Segregación en el tren según NOM-021-SCT2", "Balizado y QR vigentes cuando aplique (petrolíferos)"],
        "estencilado": ["Marca de especificación: DOT · 117 (clase) · J (chaqueta y protección de cabeza) · 100 (psi de prueba) · "
                        "material (sin letra = acero al carbono) · W (soldadura por fusión)",
                        "Carteles de material peligroso por clase (NOM-004-SCT/2008)",
                        "Balizado de petrolíferos: calcomanía reflejante de 1.60 x 1.70 m con datos de permiso y QR"],
    },
}

# Modelos de referencia. Medidas en metros; tara y capacidad en kg (convertidas de toneladas métricas).
MODELOS = [
    ("GON-REF-1", "gondola", "Góndola de referencia (Ferromex)", 17.4, 3.2, 2.9, 30400, 96900, {},
     "Presentación «Góndola»: valores tomados de Ferromex."),
    ("GON-REF-2", "gondola", "Góndola de referencia (FreightCar America)", 17.52, 3.15, 2.78, None, None,
     {"Largo interior": "16.02 m", "Ancho interior": "2.89 m", "Altura interior": "1.67 m", "Largo sobre strikers": "16.73 m",
      "Entre centros de trucks": "12.85 m", "Voladizo": "1.93 m"},
     "Presentación «Góndola»: valores tomados de FreightCar America (sin tara ni capacidad)."),
    ("TOL-CEM", "tolva", "Tolva cementera (cubierta)", 14.2, 3.3, 4.5, 26900, 92600, {"Descarga": "gravedad o neumática según equipo"},
     "Presentación «Tolva»: datos de ejemplo."),
    ("TOL-GRA", "tolva", "Tolva granelera", 17.7, 3.2, 4.7, 28200, 101700, {}, "Presentación «Tolva»: datos de ejemplo."),
    ("FUR-50", "furgon", "Furgón 50 (sin control de temperatura)", 17.1, 3.2, 4.5, 28600, 71300, {}, "Presentación «Furgón»."),
    ("FUR-60", "furgon", "Furgón 60", 20.8, 3.2, 5.2, 36100, 93700, {"Nota": "existen variantes con control de clima"},
     "Presentación «Furgón»."),
    ("TAN-117", "tanque", "Carrotanque DOT-117J100W", 18.14, 3.25, 4.72, 41410, 88300,
     {"Capacidad del tanque": "114,698 L (30,300 gal)", "Espacio de expansión (2 %)": "2,294 L", "Carga útil": "112,404 L (29,694 gal)",
      "Carga bruta ferroviaria": "129.73 t (286,000 lb)", "Entre centros de trucks": "14.01 m", "Largo del tanque": "16.45 m",
      "Especificación": "DOT-117J100W"},
     "Presentación «Carrotanque»."),
    ("PLA-ART3", "plataforma", "Plataforma articulada de doble estiba, 3 módulos", None, None, None, None, 157160,
     {"Módulos": "3", "Capacidad por módulo": "52.39 t", "Estiba": "sencilla o doble"},
     "Presentación «Plataforma multimodal» (sin largo ni tara: captúralos de la placa)."),
    ("PLA-ART5", "plataforma", "Plataforma articulada de doble estiba, 5 módulos", None, None, None, None, 281230,
     {"Módulos": "5", "Capacidad por módulo": "56.25 t", "Estiba": "sencilla o doble"},
     "Presentación «Plataforma multimodal» (sin largo ni tara: captúralos de la placa)."),
]

def sembrar(con):
    """Carga los modelos de referencia una sola vez (si alguien los borra o edita, no se vuelven a imponer)."""
    if con.execute("SELECT 1 FROM parametro WHERE clave='modelos_carro_sembrados'").fetchone():
        return
    for cod, tipo, nombre, lon, an, al, tara, cap, datos, fuente_ in MODELOS:
        if not con.execute("SELECT 1 FROM modelo_carro WHERE codigo=?", (cod,)).fetchone():
            con.execute("""INSERT INTO modelo_carro(codigo, tipo, nombre, longitud_m, ancho_m, alto_m, tara_kg, capacidad_kg, datos, fuente, nota,
                           creado_por, creado_en) VALUES (?,?,?,?,?,?,?,?,?,?,?, 'sistema', ?)""",
                        (cod, tipo, nombre, lon, an, al, tara, cap, json.dumps(datos, ensure_ascii=False), fuente_, REFERENCIA, ahora()))
    con.execute("INSERT INTO parametro(clave, valor) VALUES ('modelos_carro_sembrados', '1')")

def _t(kg):
    return f"{kg / 1000:,.1f} t" if kg else "—"

def ficha_modelo(m):
    """Datos del modelo listos para mostrar."""
    if not m:
        return None
    datos = json.loads(m["datos"] or "{}")
    return {"id": m["id"], "codigo": m["codigo"], "nombre": m["nombre"], "tipo": m["tipo"], "tipo_nombre": TIPOS.get(m["tipo"], m["tipo"]),
            "tipo_aar": m["tipo_aar"] or "", "longitud_m": m["longitud_m"], "tara_kg": m["tara_kg"], "capacidad_kg": m["capacidad_kg"],
            "medidas": [("Longitud entre acopladores", f"{m['longitud_m']} m" if m["longitud_m"] else "—"),
                        ("Ancho", f"{m['ancho_m']} m" if m["ancho_m"] else "—"), ("Altura", f"{m['alto_m']} m" if m["alto_m"] else "—"),
                        ("Tara", _t(m["tara_kg"])), ("Capacidad de carga", _t(m["capacidad_kg"]))] + list(datos.items()),
            "fuente": m["fuente"] or "", "nota": m["nota"] or "", "activo": bool(m["activo"])}

def documentacion(con, carro):
    """Lo que la ficha del carro muestra de su tipo: modelo (si tiene) y guía del tipo."""
    m = con.execute("SELECT * FROM modelo_carro WHERE id=?", (carro["modelo_id"],)).fetchone() if carro["modelo_id"] else None
    g = GUIAS.get(carro["tipo"])
    return {"modelo": ficha_modelo(m), "guia": g, "tipo_nombre": TIPOS.get(carro["tipo"], carro["tipo"])} if (m or g) else None

@fuente("modelos_carro")
def _modelos(con):
    return [(r["id"], f"{r['nombre']} ({r['codigo']})") for r in con.execute("SELECT * FROM modelo_carro WHERE activo=1 ORDER BY tipo, nombre")]

def modelos_para_alta(con):
    return [ficha_modelo(r) for r in con.execute("SELECT * FROM modelo_carro WHERE activo=1 ORDER BY tipo, nombre")]

@vista("patio", "modelos", "Modelos de carro",
       filtros=[C("tipo", "Tipo", opciones=list(TIPOS.items()))],
       fila=[("ver_modelo", "Ver ficha"), ("patio.modelo_editar", "Editar"), ("patio.modelo_quitar", "Quitar")],
       nota="Medidas y capacidades de referencia para dar de alta carros más rápido. La placa del carro manda.")
def ver_modelos(con, f):
    sql, args = "SELECT m.*, (SELECT COUNT(*) FROM carro c WHERE c.modelo_id=m.id) usos FROM modelo_carro m WHERE 1=1", []
    if f.get("tipo"):
        sql += " AND m.tipo=?"; args.append(f["tipo"])
    out = [{"_id": m["id"], "_valores": {k: m[k] for k in ("codigo", "tipo", "nombre", "tipo_aar", "longitud_m", "ancho_m", "alto_m", "tara_kg",
                                                           "capacidad_kg", "fuente")},
            "Código": m["codigo"], "Tipo": TIPOS.get(m["tipo"], m["tipo"]), "Modelo": m["nombre"], "AAR": m["tipo_aar"] or "",
            "Largo (m)": m["longitud_m"] or "—", "Tara": _t(m["tara_kg"]), "Capacidad": _t(m["capacidad_kg"]),
            "Carros": m["usos"], "Estado": "Activo" if m["activo"] else "Retirado", "Fuente": m["fuente"] or ""}
           for m in con.execute(sql + " ORDER BY m.tipo, m.nombre", args)]
    return {"filas": out, "aviso": REFERENCIA}

CAMPOS = [C("codigo", "Código corto (p. ej. FUR-60)", req=True), C("tipo", "Tipo", req=True, opciones=list(TIPOS.items())),
          C("nombre", "Nombre del modelo", req=True), C("tipo_aar", "Tipo AAR"), C("longitud_m", "Longitud entre acopladores (m)", "numero"),
          C("ancho_m", "Ancho (m)", "numero"), C("alto_m", "Altura (m)", "numero"), C("tara_kg", "Tara (kg)", "entero"),
          C("capacidad_kg", "Capacidad de carga (kg)", "entero"), C("fuente", "De dónde salen los datos (ficha, placa, fabricante)", req=True)]

def _validar(d):
    d["codigo"] = d["codigo"].strip().upper()
    if not d["codigo"] or len(d["codigo"]) > 20:
        raise ReglaError("El código lleva de 1 a 20 caracteres.", 400)
    for k, (lo, hi) in {"longitud_m": (3, 100), "ancho_m": (1, 5), "alto_m": (1, 7)}.items():
        if d.get(k) not in (None, "") and not lo <= float(d[k]) <= hi:
            raise ReglaError(f"El valor de {k.split('_')[0]} parece fuera de rango ({lo} a {hi} m).", 400)
    for k in ("tara_kg", "capacidad_kg"):
        if d.get(k) not in (None, "") and not 1000 <= int(d[k]) <= 400000:
            raise ReglaError("Tara y capacidad van en kilogramos (1,000 a 400,000).", 400)

@accion("patio", "modelo_nuevo", "Nuevo modelo de carro", "maestros", CAMPOS,
        "Guarda las medidas de un modelo para sugerirlas al dar de alta carros.")
def modelo_nuevo(con, u, d):
    _validar(d)
    if con.execute("SELECT 1 FROM modelo_carro WHERE codigo=?", (d["codigo"],)).fetchone():
        raise ReglaError("Ya existe un modelo con ese código.")
    insertar(con, "modelo_carro", {**d, "datos": "{}", "creado_por": u["nombre"], "creado_en": ahora()})
    return {"mensaje": f"Modelo {d['codigo']} guardado."}

@accion("patio", "modelo_editar", "Editar modelo de carro", "maestros", [C("id", "Modelo", "entero", True, valor="oculto")] + CAMPOS,
        "Los carros ya dados de alta conservan sus datos; el cambio aplica a las altas nuevas.", oculta=True)
def modelo_editar(con, u, d):
    m = una(con, "SELECT * FROM modelo_carro WHERE id=?", d["id"], error="Ese modelo no existe.")
    _validar(d)
    if con.execute("SELECT 1 FROM modelo_carro WHERE codigo=? AND id<>?", (d["codigo"], m["id"])).fetchone():
        raise ReglaError("Ya existe otro modelo con ese código.")
    actualizar(con, "modelo_carro", m["id"], {k: v for k, v in d.items() if k != "id"})
    return {"mensaje": f"Modelo {d['codigo']} actualizado."}

@accion("patio", "modelo_quitar", "Quitar modelo de carro", "maestros", [C("id", "Modelo", "entero", True, valor="oculto")],
        "Si algún carro lo usa, el modelo se retira (deja de ofrecerse en el alta) pero no se borra.", oculta=True)
def modelo_quitar(con, u, d):
    m = una(con, "SELECT * FROM modelo_carro WHERE id=?", d["id"], error="Ese modelo no existe.")
    if con.execute("SELECT 1 FROM carro WHERE modelo_id=?", (m["id"],)).fetchone():
        actualizar(con, "modelo_carro", m["id"], {"activo": 0})
        return {"mensaje": f"Modelo {m['codigo']} retirado: ya no se ofrece en el alta. Los carros que lo usan lo conservan."}
    con.execute("DELETE FROM modelo_carro WHERE id=?", (m["id"],))
    return {"mensaje": f"Modelo {m['codigo']} borrado."}

def completar_alta(con, d):
    """Llena con el modelo lo que no se capturó. Lo capturado por la persona siempre gana."""
    if not d.get("modelo_id"):
        if not d.get("tipo") or not d.get("longitud_m"):
            raise ReglaError("Elige un modelo o captura al menos el tipo y la longitud.", 400)
        return []
    m = una(con, "SELECT * FROM modelo_carro WHERE id=? AND activo=1", d["modelo_id"], error="Ese modelo no existe o está retirado.")
    usados = []
    for campo in ("tipo", "tipo_aar", "longitud_m", "tara_kg", "capacidad_kg"):
        if d.get(campo) in (None, "") and m[campo] not in (None, ""):
            d[campo] = m[campo]; usados.append(campo)
    if not d.get("longitud_m"):
        raise ReglaError("Ese modelo no trae longitud: captúrala de la placa del carro.", 400)
    if d.get("tipo") != m["tipo"]:
        raise ReglaError(f"El modelo es de tipo {TIPOS.get(m['tipo'], m['tipo'])}; no coincide con el tipo capturado.", 400)
    return usados
