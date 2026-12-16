"""Red de carga de Tren Maya: tramos y terminales (información pública).

La usan los datos de inicio y el botón «Cargar tramos y terminales de Tren Maya» de Catálogos.
"""
# Fuentes: comunicados del Gobierno de México y Proyectos México (Banobras), 2025-2026. Los kilómetros, municipios y alcances
# deben confirmarse con el área de operación antes de usarlos; lo que no se conoce se deja vacío.
TRAMOS_TM = [
    ("T1", "Tramo 1 Palenque – Escárcega", "Palenque", "Escárcega", None, None, 1),
    ("T2", "Tramo 2 Escárcega – Calkiní", "Escárcega", "Calkiní", None, None, 1),
    ("T3", "Tramo 3 Calkiní – Izamal", "Calkiní", "Izamal", None, None, 1),
    ("T4", "Tramo 4 Izamal – Cancún", "Izamal", "Cancún", None, None, 1),
    ("T5", "Tramo 5 Cancún – Tulum", "Cancún", "Tulum", None, None, 0),
    ("T6", "Tramo 6 Tulum – Chetumal", "Tulum", "Chetumal", None, None, 0),
    ("T7", "Tramo 7 Chetumal – Escárcega", "Chetumal", "Escárcega", None, None, 1),
    ("RPP", "Ramal de carga Poxilá – Progreso", "Poxilá", "Progreso", 0, 48.7, 1),
    ("RPM", "Ramal Poxilá – Mérida (rehabilitado)", "Poxilá", "Mérida", 0, 18.9, 1),
]
TERMINALES_TM = [   # código, nombre, tipo, tramo, municipio, estado, especialidad, intercambio
    ("PAL", "TERMINAL DE CARGA PALENQUE", "terminal_intermodal", "T1", "Palenque", "CS",
     "Enlace con la Línea FA del Interoceánico hacia Coatzacoalcos", 1),
    ("POX", "TERMINAL MULTIMODAL POXILÁ", "terminal_intermodal", "T3", "Umán", "YU",
     "Complejo multimodal de Mérida; origen del ramal a Progreso", 0),
    ("PRG", "TERMINAL DE CARGA PROGRESO", "terminal_combustibles", "RPP", "Progreso", "YU",
     "Combustibles y carga portuaria", 0),
    ("CUN", "TERMINAL DE CARGA CANCÚN", "terminal_intermodal", "T4", "Benito Juárez", "QR",
     "Distribución a la zona hotelera; almacenamiento de combustibles", 0),
    ("CTM", "TERMINAL DE CARGA CHETUMAL", "terminal_carga", "T7", "Othón P. Blanco", "QR",
     "Segunda etapa del servicio de carga", 0),
]

# Datos de demostración por terminal: código postal y claves FSAC/SPLC FICTICIAS (las reales las asigna Railinc).
DEMO_TERMINAL = {"POX": ("97390", "10001", "900001"), "CUN": ("77500", "10002", "900002"), "PAL": ("29960", "10003", "900003"),
                 "PRG": ("97320", "10004", "900004"), "CTM": ("77000", "10005", "900005")}

# Distancias por vía entre terminales vecinas, en km. Solo Poxilá – Progreso (48.7) es un dato publicado; las demás son
# APROXIMADAS a partir de la longitud anunciada de los tramos y deben confirmarse con el área de operación.
# Las distancias entre terminales que no son vecinas se calculan sumando por la ruta más corta.
DISTANCIAS_TM = [
    ("POX", "PRG", 48.7, "Ramal de carga Poxilá – Progreso (dato publicado)"),
    ("POX", "CUN", 330, "Aproximada: tramos 3 y 4"),
    ("POX", "PAL", 560, "Aproximada: tramos 1, 2 y 3"),
    ("CUN", "CTM", 375, "Aproximada: tramos 5 y 6"),
    ("PAL", "CTM", 515, "Aproximada: tramos 1 y 7"),
]

# Vías de EJEMPLO por terminal (no es la distribución real de los patios, que no está publicada): sirven para empezar
# a trabajar y se cambian o se quitan en Catálogos → Vías.  terminal, código, nombre, tipo, largo en m, cliente (código)
VIAS_EJEMPLO_TM = [
    ("POX", "R1", "Recepción 1", "recepcion", 220, None), ("POX", "R2", "Recepción 2", "recepcion", 220, None),
    ("POX", "C1", "Clasificación 1", "clasificacion", 180, None), ("POX", "C2", "Clasificación 2", "clasificacion", 180, None),
    ("POX", "CD", "Carga Cementos Demo", "cliente", 120, "CEM"), ("POX", "T1", "Taller", "taller", 80, None),
    ("POX", "RMP", "Rampa intermodal", "rampa", 150, None), ("CUN", "P1", "Recepción Cancún", "recepcion", 250, None),
    ("CUN", "IND", "Espuela Granos Demo", "cliente", 120, "GRA"), ("PAL", "IC", "Intercambio con Línea FA", "intercambio", 400, None),
    ("PRG", "PR1", "Recepción Progreso", "recepcion", 300, None), ("PRG", "CMB", "Descarga de combustibles", "combustible", 240, None),
    ("CTM", "CH1", "Recepción Chetumal", "recepcion", 250, None),
]
