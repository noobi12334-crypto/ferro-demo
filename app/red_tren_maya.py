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
