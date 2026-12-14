#!/bin/bash
# Doble clic para abrir FerroGestión en la Mac.
cd "$(dirname "$0")" || exit 1

buscar_python() {
  local p r
  for p in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 \
           /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do
    r=$(command -v "$p" 2>/dev/null) || continue
    # sin las herramientas de Apple, /usr/bin/python3 es solo un aviso de instalación
    if [ "$r" = "/usr/bin/python3" ] && ! xcode-select -p >/dev/null 2>&1; then continue; fi
    if "$r" -c 'import sys, sqlite3; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
      echo "$r"; return 0
    fi
  done
  return 1
}

PY=$(buscar_python)
if [ -z "$PY" ]; then
  echo "A esta Mac le falta Python. Se abrirá el instalador de Apple."
  echo "1. En la ventana que aparece, presiona «Instalar» y espera a que termine."
  echo "2. Vuelve a hacer doble clic en «Abrir FerroGestion»."
  xcode-select --install 2>/dev/null || echo "Si no aparece la ventana, descarga Python desde python.org."
  read -n 1 -s -r -p "Presiona una tecla para cerrar."
  exit 1
fi

"$PY" iniciar.py --abrir "$@"
estado=$?
if [ $estado -ne 0 ]; then
  echo
  read -n 1 -s -r -p "No se pudo abrir (código $estado). Presiona una tecla para cerrar."
fi
