"""Conexión cifrada (HTTPS) para usar el programa desde otros equipos de la red local.

Usa el certificado que le indiques (FERRO_CERT y FERRO_KEY) o, si no hay, genera uno propio
(autofirmado) con el programa «openssl» del sistema. Un certificado propio cifra la conexión, pero el
navegador no lo reconoce: la primera vez muestra un aviso. Para saber que hablas con este equipo y no
con otro, compara la huella que imprime el programa con la que muestra el navegador.
"""
import hashlib, os, shutil, ssl, subprocess
from pathlib import Path

def huella(cert):
    der = ssl.PEM_cert_to_DER_cert(Path(cert).read_text())
    h = hashlib.sha256(der).hexdigest().upper()
    return ":".join(h[i:i + 2] for i in range(0, len(h), 2))

def contexto(cert, llave):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, llave)
    return ctx

def propio(carpeta, ips=()):
    """Devuelve (certificado, llave). Genera uno nuevo si no existe o si no incluye las direcciones pedidas."""
    carpeta = Path(carpeta)
    cert, llave, lista = carpeta / "ferro.crt", carpeta / "ferro.key", carpeta / "direcciones.txt"
    nombres = ["IP:127.0.0.1", "DNS:localhost"] + [f"IP:{ip}" for ip in ips if ip]
    if cert.is_file() and llave.is_file() and lista.is_file() and set(nombres) <= set(lista.read_text().split()):
        return cert, llave
    if not shutil.which("openssl"):
        raise RuntimeError("No encontré el programa «openssl» para crear el certificado. "
                           "Indica uno propio con las variables FERRO_CERT y FERRO_KEY.")
    carpeta.mkdir(parents=True, exist_ok=True)
    os.chmod(carpeta, 0o700)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "825",
                    "-keyout", str(llave), "-out", str(cert), "-subj", "/CN=FerroGestion (certificado propio)",
                    "-addext", "subjectAltName=" + ",".join(nombres), "-addext", "basicConstraints=critical,CA:FALSE",
                    "-addext", "extendedKeyUsage=serverAuth"],
                   check=True, capture_output=True, timeout=60)
    os.chmod(llave, 0o600)
    lista.write_text("\n".join(nombres) + "\n")
    return cert, llave
