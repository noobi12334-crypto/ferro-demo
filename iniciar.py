#!/usr/bin/env python3
"""Arranca FerroGestión en este equipo. No necesita instalar paquetes; requiere Python 3.9 o posterior.

  python3 iniciar.py            solo arranca
  python3 iniciar.py --abrir    arranca y abre el navegador
  python3 iniciar.py --red      además permite entrar desde teléfonos de la misma red Wi-Fi
"""
import os, socket, sys, threading, urllib.request, webbrowser
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("Se necesita Python 3.9 o posterior.")

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
os.environ.setdefault("FERRO_CLAVE_DEMO", "FerroDemo-2026")     # solo para la demostración con datos ficticios
os.environ.setdefault("FERRO_DB", str(AQUI / "ferro2.db"))

from app import VERSION               # noqa: E402
from app.main import crear_servidor   # noqa: E402

def ya_abierto(anfitrion, puerto):
    sin_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with sin_proxy.open(f"http://{anfitrion}:{puerto}/", timeout=2) as r:
            # solo cuenta si es esta misma versión; una anterior sigue en su puerto y esta toma el siguiente
            return r.headers.get("Server", "").strip() == f"FerroGestion/{VERSION}"
    except Exception:
        return False

def direccion_en_la_red():
    """Dirección de este equipo en la red local (no envía nada)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") or ip == "0.0.0.0" else ip

def main():
    abrir, red = "--abrir" in sys.argv, "--red" in sys.argv
    print("Abriendo FerroGestión… (la primera vez tarda unos segundos)", flush=True)
    ip = direccion_en_la_red() if red else None
    if red and not ip:
        sys.exit("No encontré una red. Conecta la computadora al Wi-Fi y vuelve a intentar.")
    servidor = None
    for puerto in range(8000, 8011):
        if ya_abierto("127.0.0.1", puerto):
            if red and not ya_abierto(ip, puerto):
                sys.exit("FerroGestión ya está abierto sin acceso para teléfonos. "
                         "Cierra esa ventana de Terminal y vuelve a abrir este icono.")
            print(f"FerroGestión ya está abierto en http://{ip if red else '127.0.0.1'}:{puerto}")
            if abrir:
                webbrowser.open(f"http://127.0.0.1:{puerto}")
            return
        try:
            servidor = crear_servidor(puerto=puerto, red=red)
            break
        except OSError:
            continue
    if not servidor:
        sys.exit("No hay un puerto libre entre 8000 y 8010.")
    puerto = servidor.server_address[1]
    url = f"http://127.0.0.1:{puerto}"
    print(f"\nFerroGestión está funcionando en {url}")
    print(f"Usuario: admin    Contraseña inicial: {os.environ['FERRO_CLAVE_DEMO']}")
    if red:
        print(f"\n>>> EN TU TELÉFONO (mismo Wi-Fi) abre:  http://{ip}:{puerto}")
        print("Antes, cambia aquí en la computadora la contraseña del usuario (botón Contraseña).")
        print("Usa esto solo en una red privada y con datos de prueba: la conexión no va cifrada.")
    print("\nDeja esta ventana abierta. Para cerrar el programa, cierra la ventana o presiona Control+C.\n", flush=True)
    if abrir:
        threading.Timer(0.8, webbrowser.open, [url]).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nPrograma cerrado.")
    finally:
        servidor.server_close()

if __name__ == "__main__":
    main()
