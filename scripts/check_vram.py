#!/usr/bin/env python3
"""
Comprueba que un ROM no depende de escribir VRAM desde la CPU con la LCD
encendida.

En hardware real la VRAM solo acepta escrituras durante el VBlank y el modo 0;
lo que se escribe mientras la PPU dibuja se descarta sin avisar. El emulador
incluido (gbemu) no modela ese bloqueo, asi que un juego que pinta celda a celda
"funciona" aqui y en consola sale con letras a medias y bloques sueltos. Este
script tapa ese agujero: ejecuta el ROM dos veces con la misma secuencia de
entradas, una de ellas descartando las escrituras de CPU a 0x8000-0x9FFF
mientras la LCD esta encendida, y compara la pantalla.

Uso:
    python scripts/check_vram.py <proyecto|rom> [--frames 300] [--json] [--brief]

Codigos de salida: 0 = limpio, 1 = la pantalla cambia (corrupcion real),
2 = hay escrituras ilegales pero la pantalla coincide (riesgo).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import gbc_common as gbc  # noqa: E402

#: Botones que se pulsan en orden para sacar al juego del titulo y moverlo.
KEY_CYCLE = ("start", "right", "right", "up", "a", "left", "up", "b", "down", "a")


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="VRAM solo en VBlank (chequeo de hardware).")
    p.add_argument("target", help="directorio del proyecto o ruta al .gbc/.gb")
    p.add_argument("--frames", type=int, default=300, help="frames a emular (default 300)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--brief", action="store_true", help="solo el resultado")
    return p.parse_args(argv)


def resolve_rom(target: Path) -> Path:
    if target.is_file():
        return target
    if not target.is_dir():
        gbc.fail(f"{target} no existe")
    cfg = gbc.load_project(target)
    rom = target / "build" / Path(str(cfg.get("rom", "game.gbc"))).name
    if not rom.is_file():
        gbc.fail(f"Falta {rom}; ejecuta build.py antes")
    return rom


def strict_class(base):
    """Subclase de GB que descarta las escrituras ilegales a VRAM."""

    class StrictGB(base):
        def __init__(self, rom: bytes):
            super().__init__(rom)
            self.illegal_writes = 0

        def write(self, addr: int, value: int) -> None:
            if 0x8000 <= addr < 0xA000 and (self.io[0x40] & 0x80) and self.ly < 144:
                self.illegal_writes += 1
                return
            super().write(addr, value)

    return StrictGB


def play(gb, frames: int) -> None:
    """Titulo -> empezar -> ciclo de botones, igual en las dos ejecuciones."""
    gb.run_frames(60)
    gb.set_keys(["start"])
    gb.run_frames(6)
    gb.set_keys([])
    gb.run_frames(40)
    step = 0
    while gb.frames < frames:
        gb.set_keys([KEY_CYCLE[step % len(KEY_CYCLE)]])
        gb.run_frames(4)
        gb.set_keys([])
        gb.run_frames(8)
        step += 1


def main(argv=None) -> int:
    args = parse_args(argv)
    rom = resolve_rom(Path(args.target).resolve())

    try:
        from gbemu import GB  # type: ignore
    except Exception as exc:  # pragma: no cover - el modulo vive al lado
        if args.json:
            print(json.dumps({"ok": False, "available": False, "reason": str(exc)}))
        else:
            print(f"[aviso] gbemu no importable: {exc}")
        return 2

    data = rom.read_bytes()
    normal = GB(data)
    strict = strict_class(GB)(data)
    for gb in (normal, strict):
        play(gb, args.frames)

    a = normal.render()
    b = strict.render()
    diff = sum(1 for pa, pb in zip(a, b) if tuple(pa) != tuple(pb))

    if diff:
        code = 1
    elif strict.illegal_writes:
        code = 2
    else:
        code = 0

    report = {
        "ok": code == 0,
        "rom": str(rom),
        "frames": normal.frames,
        "pixeles_distintos": diff,
        "pixeles_totales": len(a),
        "escrituras_ilegales": strict.illegal_writes,
        "codigo": code,
    }
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif args.brief:
        print(
            f"VRAM {'ok' if code == 0 else ('FALLO' if code == 1 else 'AVISO')} "
            f"distintos={diff}/{len(a)} ilegales={strict.illegal_writes}"
        )
    else:
        print(f"ROM        {rom}")
        print(f"Frames     {normal.frames}")
        print(f"Pantalla   {diff} pixeles distintos de {len(a)}")
        print(f"Escrituras {strict.illegal_writes} a VRAM con la LCD encendida")
        if code == 1:
            print("\n[FALLO] La pantalla cambia al bloquear la VRAM: el juego escribe")
            print("        fuera del VBlank y en consola saldra corrupto.")
            print("        Pinta en WRAM y vuelca en el VBlank (o usa GDMA).")
        elif code == 2:
            print("\n[AVISO] La pantalla coincide, pero hay escrituras que el")
            print("        hardware descarta: pueden verse como parpadeos.")
        else:
            print("\nRESULTADO: OK (la VRAM solo se toca cuando el PPU lo permite)")
    return code


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
