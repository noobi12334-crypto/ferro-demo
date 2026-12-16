#!/usr/bin/env python3
"""Arranca FerroGestión en este equipo. No necesita instalar paquetes; requiere Python 3.9 o posterior.

  python3 iniciar.py            solo arranca
  python3 iniciar.py --abrir    arranca y abre el navegador
  python3 iniciar.py --red      además permite entrar desde teléfonos de la misma red Wi-Fi
  python3 iniciar.py --red --https   lo mismo, con la conexión cifrada (recomendado en la red)

Con --https usa el certificado de FERRO_CERT y FERRO_KEY o, si no hay, crea uno propio en «certificados».
"""
import os, socket, ssl, sys, threading, urllib.request, webbrowser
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
    """¿Ya corre esta versión en ese puerto? Devuelve "http", "https" o None."""
    local = ssl.create_default_context()
    local.check_hostname, local.verify_mode = False, ssl.CERT_NONE        # solo para preguntar a este mismo equipo
    sin_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=local))
    for esquema in ("http", "https"):
        try:
            with sin_proxy.open(f"{esquema}://{anfitrion}:{puerto}/", timeout=2) as r:
                # solo cuenta si es esta misma versión; una anterior sigue en su puerto y esta toma el siguiente
                if r.headers.get("Server", "").strip() == f"FerroGestion/{VERSION}":
                    return esquema
        except Exception:
            continue
    return None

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
    abrir, red, cifrado = "--abrir" in sys.argv, "--red" in sys.argv, "--https" in sys.argv
    print("Abriendo FerroGestión… (la primera vez tarda unos segundos)", flush=True)
    ip = direccion_en_la_red() if red else None
    if red and not ip:
        sys.exit("No encontré una red. Conecta la computadora al Wi-Fi y vuelve a intentar.")
    https = None
    if cifrado:
        from app import certificado
        try:
            if os.environ.get("FERRO_CERT") and os.environ.get("FERRO_KEY"):
                https = (os.environ["FERRO_CERT"], os.environ["FERRO_KEY"])
            else:
                https = certificado.propio(AQUI / "certificados", [ip] if ip else [])
            certificado.contexto(*https)          # revisa que el certificado y la llave sirvan antes de arrancar
        except Exception as e:
            sys.exit(f"No se pudo preparar la conexión cifrada: {e}")
    esquema = "https" if https else "http"
    servidor = None
    for puerto in range(8000, 8011):
        abierto = ya_abierto("127.0.0.1", puerto)
        if abierto:
            if red and not ya_abierto(ip, puerto):
                sys.exit("FerroGestión ya está abierto sin acceso para teléfonos. "
                         "Cierra esa ventana de Terminal y vuelve a abrir este icono.")
            print(f"FerroGestión ya está abierto en {abierto}://{ip if red else '127.0.0.1'}:{puerto}")
            if abrir:
                webbrowser.open(f"{abierto}://127.0.0.1:{puerto}")
            return
        try:
            servidor = crear_servidor(puerto=puerto, red=red, https=https)
            break
        except OSError:
            continue
    if not servidor:
        sys.exit("No hay un puerto libre entre 8000 y 8010.")
    puerto = servidor.server_address[1]
    url = f"{esquema}://127.0.0.1:{puerto}"
    print(f"\nFerroGestión está funcionando en {url}")
    print(f"Usuario: admin    Contraseña inicial: {os.environ['FERRO_CLAVE_DEMO']}")
    if https:
        print("\nConexión cifrada (HTTPS). Huella SHA-256 del certificado:")
        print("  " + certificado.huella(https[0]))
        if not os.environ.get("FERRO_CERT"):
            print("Es un certificado propio: el navegador mostrará un aviso la primera vez. Compara la huella antes de aceptarlo.")
    if red:
        print(f"\n>>> EN TU TELÉFONO (mismo Wi-Fi) abre:  {esquema}://{ip}:{puerto}")
        print("Antes, cambia aquí en la computadora la contraseña del usuario (botón Acceso).")
        if not https:
            print("La conexión NO va cifrada: úsalo solo en una red privada y con datos de prueba, o arranca con --https.")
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
