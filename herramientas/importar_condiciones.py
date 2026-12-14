#!/usr/bin/env python3
"""Carga en el catálogo los códigos de condición de envío desde TU copia del directorio (.docx).

El directorio no viene incluido en el programa: es material de Railinc y cada usuario carga el suyo.
Uso:  python3 herramientas/importar_condiciones.py ruta/al/directorio.docx [ruta/a/ferro2.db]
"""
import sys, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import db, nucleo   # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

def leer(ruta):
    with zipfile.ZipFile(ruta) as z:
        if z.getinfo("word/document.xml").file_size > 80_000_000:
            raise SystemExit("El documento es demasiado grande.")
        xml = z.read("word/document.xml")
    codigos = {}
    for tabla in ET.fromstring(xml).iter(W + "tbl"):
        filas = [["".join(t.text or "" for t in c.iter(W + "t")).strip() for c in r.findall(W + "tc")] for r in tabla.findall(W + "tr")]
        if not filas or not {"Código", "Título", "Tema", "Categoría"} <= set(filas[0]):
            continue
        cab = filas[0]
        for f in filas[1:]:
            d = dict(zip(cab, f))
            c = d.get("Código", "")
            if len(c) == 4 and c.isalnum() and c.isupper():
                codigos[c] = (d.get("Título", ""), d.get("Tema", ""), d.get("Categoría", ""))
    return codigos

def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    codigos = leer(sys.argv[1])
    if not codigos:
        raise SystemExit("No se encontró el índice (tabla con Código, Tema, Título y Categoría).")
    con = db.conectar(sys.argv[2] if len(sys.argv) > 2 else None)
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='condicion_envio'").fetchone():
        raise SystemExit("La base todavía no existe: arranca primero el programa con «python3 iniciar.py».")
    with nucleo.transaccion(con):
        for c, (titulo, tema, cat) in codigos.items():
            con.execute("""INSERT INTO condicion_envio(codigo,titulo,tema,categoria) VALUES(?,?,?,?)
                ON CONFLICT(codigo) DO UPDATE SET titulo=excluded.titulo, tema=excluded.tema, categoria=excluded.categoria""", (c, titulo, tema, cat))
        nucleo.registrar(con, "herramienta", "importar_condiciones", {"codigos": len(codigos)})
    con.close()
    print(f"{len(codigos)} códigos cargados.")

if __name__ == "__main__":
    main()
