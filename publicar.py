#!/usr/bin/env python3
"""Arranca FerroGestión como sitio en internet, detrás de un servicio que pone el HTTPS (por ejemplo Render).

Se configura con variables de entorno:
  FERRO_CLAVE_ADMIN  obligatoria: contraseña del usuario «admin» al crear la base (mínimo 12 caracteres). Guárdala
                     como secreto del servicio, nunca en el código. Después se cambia desde la web.
  FERRO_DB           ruta de la base, en un disco que no se borre (p. ej. /var/data/ferro.db).
  FERRO_HOSTS        nombres de sitio permitidos, separados por coma. En Render basta RENDER_EXTERNAL_HOSTNAME,
                     que el servicio pone solo.
  FERRO_MARCA        «neutral» quita el nombre, el logo y los colores de Tren Maya.
  PORT               puerto donde escuchar (lo pone el servicio).

La base nueva lleva datos FICTICIOS de demostración. No subas tu ferro2.db.
"""
import os, sys
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("Se necesita Python 3.9 o posterior.")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.main import crear_servidor   # noqa: E402

def main():
    clave = os.environ.get("FERRO_CLAVE_ADMIN", "")
    if len(clave) < 12:
        sys.exit("Falta FERRO_CLAVE_ADMIN (mínimo 12 caracteres). Defínela como secreto del servicio.")
    hosts = [h for h in os.environ.get("FERRO_HOSTS", "").split(",") + [os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")] if h.strip()]
    if not hosts:
        sys.exit("Falta FERRO_HOSTS con el nombre del sitio (p. ej. ferrogestion.onrender.com).")
    ruta = os.environ.get("FERRO_DB")
    if not ruta:
        sys.exit("Falta FERRO_DB con la ruta de la base en el disco permanente.")
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    servidor = crear_servidor(ruta, puerto=int(os.environ.get("PORT", "8000")), publico=hosts, clave_admin=clave)
    print(f"FerroGestión publicado para: {', '.join(hosts)}", flush=True)
    try:
        servidor.serve_forever()
    finally:
        servidor.server_close()

if __name__ == "__main__":
    main()
