#!/usr/bin/env python3
"""
Comprueba que el juego no depende de escribir VRAM desde la CPU con la LCD
encendida.

En hardware real, la VRAM solo acepta escrituras de la CPU durante el VBlank y
el modo 0; lo que se escribe mientras la PPU dibuja se descarta sin avisar. El
emulador incluido (gbemu) no modela ese bloqueo, asi que un juego que pinta
celda a celda "funciona" aqui y sale corrupto en consola. Este test tapa el
agujero: ejecuta el ROM con todas las escrituras de CPU a 0x8000-0x9FFF
descartadas mientras la LCD esta encendida y compara la pantalla, pixel a pixel,
con la ejecucion normal.

El DMA general no pasa por ahi (escribe la VRAM directamente), que es
justamente el mecanismo que usa hud_flush() en el VBlank.

Uso:
    python tools/test_vram.py build/tetris-demo.gbc
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from gbemu import GB  # noqa: E402


class StrictGB(GB):
    """GB con el bloqueo de VRAM del hardware: LCD encendida, escritura perdida."""

    def __init__(self, rom: bytes):
        super().__init__(rom)
        self.illegal_writes = 0

    def write(self, addr: int, value: int) -> None:
        if 0x8000 <= addr < 0xA000 and (self.io[0x40] & 0x80) and self.ly < 144:
            self.illegal_writes += 1
            return
        super().write(addr, value)


def play(gb: GB, script: list) -> None:
    """Misma secuencia de entradas para las dos ejecuciones."""
    for keys, frames in script:
        gb.set_keys(keys)
        gb.run_frames(frames)
    gb.set_keys([])


def script() -> list:
    seq = [([], 50), (["start"], 4), ([], 12)]
    plan = [("left", 3), ("up", 1), ("a", 2), ("right", 5), ("a", 2),
            ("left", 2), ("up", 1), ("a", 2), ("start", 3), ("start", 3)]
    for key, times in plan:
        for _ in range(times):
            seq.append(([key], 3))
        seq.append(([], 18))
    return seq


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="VRAM solo en VBlank (test de hardware).")
    p.add_argument("rom")
    args = p.parse_args(argv)
    rom = Path(args.rom).resolve()
    data = rom.read_bytes()

    normal = GB(data)
    strict = StrictGB(data)
    for gb in (normal, strict):
        play(gb, script())

    a = normal.render()
    b = strict.render()
    diff = sum(1 for pa, pb in zip(a, b) if tuple(pa) != tuple(pb))
    total = len(a)

    ok = diff == 0
    print(f"VRAM ok={ok} pixeles_distintos={diff}/{total} "
          f"escrituras_ilegales_evitadas={strict.illegal_writes}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
