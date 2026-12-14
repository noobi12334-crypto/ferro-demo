#!/bin/bash
# Doble clic para usar FerroGestión también desde un teléfono de la misma red Wi-Fi.
cd "$(dirname "$0")" || exit 1
exec /bin/bash "./Abrir FerroGestion.command" --red
