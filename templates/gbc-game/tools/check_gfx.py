#!/usr/bin/env python3
"""Comprueba que src/gfx/*.c siga coincidiendo con gfx/*.png.

Atajo de `tools/` para el proyecto en el que estas: no guarda una copia del
validador (que se quedaria vieja al actualizar el paquete) sino que localiza
`scripts/check_gfx.py` del paquete gbc y delega en el.

Uso:
    python tools/check_gfx.py                  # este proyecto, todos los assets
    python tools/check_gfx.py --asset tileset  # solo uno
    python tools/check_gfx.py --json
    python tools/check_gfx.py --brief           # solo fallos y resumen
    python tools/check_gfx.py otra-carpeta     # otro proyecto

Resolucion del script, por orden:
    1. --script <ruta>          (explicita)
    2. $GBC_AGENT_HOME/scripts/check_gfx.py  (o $GBC_AGENT, como build.bat)
    3. ascendiendo desde esta carpeta: <dir>/scripts/check_gfx.py y
       <dir>/gbc/scripts/check_gfx.py

Si copias la plantilla a una carpeta sin el paquete al lado, exporta
GBC_AGENT_HOME (o GBC_AGENT) a la carpeta que contiene `scripts/`.

Codigos de salida: 0 = todo coincide, 1 = hay diferencias, 2 = no se pudo
resolver el paquete o el proyecto.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
SCRIPT_NAME = Path("scripts") / "check_gfx.py"
VALUE_FLAGS = {"--asset"}  # flags de check_gfx.py que consumen el argumento siguiente


def candidate_scripts() -> list[Path]:
    """Rutas donde puede estar el validador, de la mas explicita a la mas vaga."""
    out: list[Path] = []
    for var in ("GBC_AGENT_HOME", "GBC_AGENT"):
        env = os.environ.get(var)
        if env:
            out.append(Path(env) / SCRIPT_NAME)
    for base in [HERE, *HERE.parents]:
        out.append(base / SCRIPT_NAME)
        out.append(base / "gbc" / SCRIPT_NAME)
    return out


def find_script(explicit: str | None) -> Path | None:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        return path if path.is_file() else None
    for path in candidate_scripts():
        if path.is_file():
            return path.resolve()
    return None


def main(argv: list[str]) -> int:
    rest: list[str] = []
    explicit: str | None = None
    project: str | None = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--script":
            i += 1
            if i >= len(argv):
                print("error: --script necesita una ruta", file=sys.stderr)
                return 2
            explicit = argv[i]
        elif arg.startswith("--script="):
            explicit = arg.split("=", 1)[1]
        elif arg == "--project":
            i += 1
            if i >= len(argv):
                print("error: --project necesita una ruta", file=sys.stderr)
                return 2
            project = argv[i]
        elif arg.startswith("--project="):
            project = arg.split("=", 1)[1]
        elif arg.startswith("-"):
            rest.append(arg)
            # Flags del validador que llevan un valor: hay que copiarlo tambien,
            # o el valor se confundiria con el directorio del proyecto.
            if arg in VALUE_FLAGS and i + 1 < len(argv):
                i += 1
                rest.append(argv[i])
        else:
            # Primer argumento suelto = proyecto; el resto, para el validador.
            if project is None:
                project = arg
            else:
                rest.append(arg)
        i += 1

    script = find_script(explicit)
    if script is None:
        if explicit:
            print(f"error: no existe el script indicado: {explicit}", file=sys.stderr)
            return 2
        print(
            "error: no encuentro scripts/check_gfx.py del paquete gbc.\n"
            "       Exporta GBC_AGENT_HOME a la carpeta del paquete, pasa\n"
            "       --script <ruta> o ejecuta directamente\n"
            "         python <paquete>/scripts/check_gfx.py <proyecto>",
            file=sys.stderr,
        )
        return 2

    target = Path(project).expanduser().resolve() if project else PROJECT
    if not (target / "project.json").is_file():
        print(f"error: {target} no parece un proyecto (falta project.json)", file=sys.stderr)
        return 2

    cmd = [sys.executable, str(script), str(target), *rest]
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
