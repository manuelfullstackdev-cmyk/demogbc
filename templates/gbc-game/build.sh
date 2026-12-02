#!/usr/bin/env sh
# Compila y verifica este proyecto sin GNU Make: todo pasa por los scripts de
# gbc. Uso:  ./build.sh            (compila)
#                 ./build.sh verify     (compila + verificacion completa)
#                 ./build.sh clean      (compilacion limpia)
#                 ./build.sh verify --frames 90 --screenshot build/shot.png --brief
set -eu

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
AGENT=${GBC_AGENT:-"$HERE/../.."}
# La plantilla vive en gbc/templates/gbc-game; al copiarla a la raiz del
# SDK, ..\.. deja de apuntar al paquete. Prueba el hermano antes de fallar.
if [ -z "${GBC_AGENT:-}" ] && [ ! -f "$AGENT/scripts/build.py" ] \
   && [ -f "$HERE/../gbc/scripts/build.py" ]; then
    AGENT="$HERE/../gbc"
fi

if [ ! -f "$AGENT/scripts/build.py" ]; then
    echo "[error] No encuentro gbc/scripts. Define GBC_AGENT con la ruta del paquete." >&2
    exit 1
fi

PYTHON=${PYTHON:-python3}
command -v "$PYTHON" >/dev/null 2>&1 || PYTHON=python

case "${1:-build}" in
    verify) shift; exec "$PYTHON" "$AGENT/scripts/verify.py" "$HERE/." --frames 120 "$@" ;;
    clean)  shift; exec "$PYTHON" "$AGENT/scripts/build.py" "$HERE/." --clean "$@" ;;
    build)  if [ "$#" -gt 0 ]; then shift; fi
            exec "$PYTHON" "$AGENT/scripts/build.py" "$HERE/." "$@" ;;
    *)      exec "$PYTHON" "$AGENT/scripts/build.py" "$HERE/." "$@" ;;
esac
