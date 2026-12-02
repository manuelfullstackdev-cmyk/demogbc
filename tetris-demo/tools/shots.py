#!/usr/bin/env python3
"""
Genera las capturas de QA del demo: titulo, partida, pausa, borrado de linea y
game over, todo desde el ROM compilado.

Uso:
    python tools/shots.py build/tetris-demo.gbc --outdir scratch
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from gbemu import GB, write_png  # noqa: E402

FIELD_W = 10


def symbols(rom: Path) -> dict:
    text = rom.with_suffix(".noi").read_text(encoding="utf-8", errors="replace")
    return {m.group(1): int(m.group(2), 16) for m in re.finditer(r"DEF\s+(\w+)\s+0x([0-9A-Fa-f]+)", text)}


class Game:
    def __init__(self, rom: Path):
        self.gb = GB(rom.read_bytes())
        self.sym = symbols(rom)

    def rd(self, name: str) -> int:
        return self.gb.wram0[self.sym[name] - 0xC000]

    def set_row(self, y: int, values) -> None:
        base = self.sym["_board"] - 0xC000 + y * FIELD_W
        for x, v in enumerate(values):
            self.gb.wram0[base + x] = v & 0xFF

    def wait_state(self, wanted: int, limit: int = 300) -> None:
        for _ in range(limit):
            if self.rd("_game_state") == wanted:
                return
            self.gb.run_frames(1)

    def press(self, keys, frames: int = 8) -> None:
        self.gb.set_keys(keys)
        self.gb.run_frames(frames)
        self.gb.set_keys([])

    def settle(self, frames: int = 40) -> None:
        """Espera a que el volcado por filas termine y la LCD este encendida."""
        self.gb.run_frames(frames)
        for _ in range(30):
            if self.gb.io[0x40] & 0x80:
                break
            self.gb.run_frames(1)
        self.gb.run_frames(2)

    def repaint(self) -> None:
        """Pausa y reanuda: el juego repinta el campo entero al volver."""
        self.press(["start"], 10)
        self.wait_state(2)
        self.settle(30)
        self.press(["start"], 10)
        self.wait_state(1)
        self.settle(40)

    def shot(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_png(str(path), self.gb.render())


def play_pieces(g: Game, count: int) -> None:
    """Coloca piezas variadas para que la captura tenga un tablero creible."""
    plan = [(0, 0), (-3, 0), (2, 1), (-1, 0), (3, 0), (-2, 1), (1, 0), (0, 1)]
    for i in range(count):
        shift, rot = plan[i % len(plan)]
        for _ in range(abs(shift)):
            g.press(["left" if shift < 0 else "right"], 4)
        for _ in range(rot):
            g.press(["up"], 4)
        g.press(["a"], 4)
        g.gb.run_frames(22)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Capturas de QA del demo.")
    p.add_argument("rom")
    p.add_argument("--outdir", default="scratch")
    args = p.parse_args(argv)
    rom = Path(args.rom).resolve()
    out = Path(args.outdir)

    g = Game(rom)
    g.gb.run_frames(80)                  # titulo con PRESS START encendido
    g.shot(out / "01-titulo.png")

    g.press(["start"], 10)
    g.wait_state(1)
    g.settle(40)
    g.shot(out / "02-partida.png")       # pieza arriba, fantasma abajo

    play_pieces(g, 8)
    g.settle(10)
    g.shot(out / "03-tablero.png")

    g.press(["start"], 10)
    g.wait_state(2)
    g.settle(30)
    g.shot(out / "04-pausa.png")
    g.press(["start"], 10)
    g.wait_state(1)
    g.settle(40)

    # Dos filas completas: al fijar la siguiente pieza se borran con parpadeo.
    full = [1, 2, 3, 4, 5, 6, 7, 1, 2, 3]
    g.set_row(16, full)
    g.set_row(17, full)
    g.repaint()

    g.gb.set_keys(["a"])
    g.wait_state(3, 200)                  # hasta que empieza el borrado
    for _ in range(60):                   # busca el frame en blanco del parpadeo
        g.gb.run_frames(1)
        if g.gb.bg_tile(0, 17) == 3 and g.gb.bg_tile(0, 16) == 3:
            break
    g.gb.set_keys([])
    g.shot(out / "05-linea.png")         # filas en blanco (parpadeo)
    g.settle(50)
    g.shot(out / "06-tras-borrar.png")

    # Game over: filas 0-1 tapadas menos una columna.
    hole = [0] + [7] * (FIELD_W - 1)
    g.set_row(0, hole)
    g.set_row(1, hole)
    g.press(["a"], 10)
    g.settle(60)
    g.shot(out / "07-gameover.png")
    print(f"state={g.rd('_game_state')} lines={g.rd('_lines_total')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
