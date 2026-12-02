#!/usr/bin/env python3
"""
Pruebas de reglas sobre el ROM real, con gbemu como libreria.

Escribe el tablero por la direccion que da el .noi (el array `board` esta
exportado a proposito) y comprueba lo que el jugador veria: lineas, puntuacion
y game over. Cada caso imprime UNA linea, como pide AGENT.md.

Uso:
    python tools/test_rules.py build/tetris-demo.gbc
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from gbemu import GB  # noqa: E402

FIELD_W = 10
FIELD_H = 18


def symbols(rom: Path) -> dict:
    noi = rom.with_suffix(".noi")
    text = noi.read_text(encoding="utf-8", errors="replace")
    return {m.group(1): int(m.group(2), 16) for m in re.finditer(r"DEF\s+(\w+)\s+0x([0-9A-Fa-f]+)", text)}


class Game:
    def __init__(self, rom: Path):
        self.gb = GB(rom.read_bytes())
        self.sym = symbols(rom)
        self.gb.run_frames(45)          # titulo
        self.press(["start"], 6)
        self.wait_state(1)
        self.gb.run_frames(60)          # la transicion pinta el campo en varios ticks

    def rd(self, name: str) -> int:
        return self.gb.wram0[self.sym[name] - 0xC000]

    def u16(self, name: str) -> int:
        base = self.sym[name] - 0xC000
        return self.gb.wram0[base] | (self.gb.wram0[base + 1] << 8)

    def wr(self, name: str, value: int) -> None:
        self.gb.wram0[self.sym[name] - 0xC000] = value & 0xFF

    def board_addr(self) -> int:
        return self.sym["_board"] - 0xC000

    def set_row(self, y: int, values) -> None:
        base = self.board_addr() + y * FIELD_W
        for x, v in enumerate(values):
            self.gb.wram0[base + x] = v & 0xFF

    def row(self, y: int) -> list:
        base = self.board_addr() + y * FIELD_W
        return list(self.gb.wram0[base : base + FIELD_W])

    def wait_state(self, wanted: int, limit: int = 240) -> None:
        for _ in range(limit):
            if self.rd("_game_state") == wanted:
                return
            self.gb.run_frames(1)

    def press(self, keys, frames: int = 10) -> None:
        self.gb.set_keys(keys)
        self.gb.run_frames(frames)
        self.gb.set_keys([])

    def repaint(self) -> None:
        """Start (pausa) y Start (seguir) obliga a repintar todo el campo."""
        self.press(["start"], 10)
        self.gb.run_frames(60)
        self.press(["start"], 10)
        self.gb.run_frames(60)


def test_line(game: Game) -> str:
    full = [1, 2, 3, 4, 5, 6, 7, 1, 2, 3]
    game.set_row(16, full)
    game.set_row(17, full)
    game.repaint()
    before = game.row(17)

    game.press(["a"], 10)                # cae la pieza; al fijarse borra 2 lineas
    game.gb.run_frames(70)              # 18 ticks de parpadeo + spawn

    base = game.sym["_lines_total"] - 0xC000
    lines = game.gb.wram0[base] | (game.gb.wram0[base + 1] << 8)
    sbase = game.sym["_score"] - 0xC000
    score = int.from_bytes(bytes(game.gb.wram0[sbase : sbase + 4]), "little")
    after = game.row(17)
    ok = lines == 2 and score >= 300 and after != before
    return f"LINEAS ok={ok} lines={lines} score={score} fila17_cambiada={after != before}"


def test_game_over(game: Game) -> str:
    # Filas 0-1 llenas menos la columna 0: no son linea completa (no se
    # borrarian) y tapan las celdas donde nace la siguiente pieza.
    game.press(["a"], 10)
    game.gb.run_frames(30)
    hole = [0] + [7] * (FIELD_W - 1)
    game.set_row(0, hole)
    game.set_row(1, hole)
    game.press(["a"], 10)
    game.gb.run_frames(60)
    state = game.rd("_game_state")
    return f"GAMEOVER ok={state == 4} state={state}"


def test_cycle(game: Game) -> str:
    """Game over -> START (titulo) -> START (partida nueva), con record."""
    game.press(["a"], 10)
    game.gb.run_frames(20)
    hole = [0] + [7] * (FIELD_W - 1)
    game.set_row(0, hole)
    game.set_row(1, hole)
    game.press(["a"], 10)
    game.gb.run_frames(45)
    over = game.rd("_game_state") == 4
    hi = game.u16("_best")

    game.press(["start"], 10)
    game.gb.run_frames(12)
    title = game.rd("_game_state") == 0

    game.press(["start"], 10)
    game.gb.run_frames(25)
    play = game.rd("_game_state") == 1
    empty = sum(sum(game.row(y)) for y in range(FIELD_H)) == 0
    score = game.u16("_score")
    hi2 = game.u16("_best")
    ok = over and title and play and empty and score == 0 and hi2 == hi and hi > 0
    return (f"CICLO ok={ok} over={over} titulo={title} nueva={play} "
            f"score={score} tablero_vacio={empty} record={hi2}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Reglas del Tetris sobre el ROM.")
    p.add_argument("rom")
    args = p.parse_args(argv)
    rom = Path(args.rom).resolve()

    g = Game(rom)
    start_state = g.rd("_game_state")
    print(f"ARRANQUE ok={start_state == 1} state={start_state}")
    print(test_line(g))
    print(test_game_over(g))
    print(test_cycle(g))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
