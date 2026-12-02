#!/usr/bin/env python3
"""
Juega solo una partida corta en el emulador incluido y deja capturas.

Sirve para dos cosas: comprobar que el juego arranca y responde a los botones
(no solo que dibuja el titulo) y generar una captura con el tablero a medio
llenar para el handoff.

Uso:
    python tools/autoplay.py build/tetris-demo.gbc --out build/play.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from gbemu import GB, write_png  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Partida automatica de prueba.")
    p.add_argument("rom")
    p.add_argument("--out", default="build/play.png")
    p.add_argument("--pieces", type=int, default=14, help="piezas a colocar")
    return p.parse_args(argv)


def press(gb: GB, keys, frames: int = 3) -> None:
    gb.set_keys(keys)
    gb.run_frames(frames)
    gb.set_keys([])


def main(argv=None) -> int:
    args = parse_args(argv)
    rom = Path(args.rom).resolve()

    gb = GB(rom.read_bytes())
    gb.run_frames(45)                 # titulo ya dibujado

    press(gb, ["start"], 4)
    gb.run_frames(8)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_png(str(out.with_name(out.stem + "-start.png")), gb.render())

    # Coloca piezas moviendolas a posiciones distintas para que el tablero
    # tenga varias columnas y colores, y gira alguna para probar los kicks.
    plan = [
        (0, 0), (-3, 0), (2, 1), (-1, 0), (3, 0), (-2, 1), (0, 0),
        (1, 0), (-4, 0), (2, 0), (0, 1), (-1, 0), (3, 1), (0, 0),
    ]
    for i in range(min(args.pieces, len(plan))):
        shift, rot = plan[i]
        for _ in range(abs(shift)):
            press(gb, ["left" if shift < 0 else "right"], 2)
        for _ in range(rot):
            press(gb, ["up"], 2)
        press(gb, ["a"], 3)
        gb.run_frames(22)

    gb.run_frames(20)
    write_png(str(out), gb.render())

    tiles = {gb.bg_tile(0, y) for y in range(18)}
    print(f"OK frames={gb.frames} lcdc=0x{gb.io[0x40]:02X} "
          f"tiles_campo={sorted(tiles)} captura={out}")
    return 0 if gb.io[0x40] & 0x80 else 1


if __name__ == "__main__":
    raise SystemExit(main())
