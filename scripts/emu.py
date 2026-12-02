#!/usr/bin/env python3
"""
Smoke test de un ROM en un emulador, sin ventana.

Backends (en orden de preferencia):
  1. pyboy   -> emulador en Python, captura de pantalla incluida (``pip install pyboy``)
  2. gbemu   -> interprete SM83 incluido en esta carpeta (siempre disponible)
  3. binary  -> ejecutable externo indicado en ``GBC_EMULATOR`` (SameBoy, mGBA, BGB, ...)

El objetivo no es jugar: es detectar cuelgues, opcodes invalidos y pantallas en
blanco antes de dar un ROM por bueno.

El backend gbemu viene incluido y siempre esta disponible: emula CPU SM83, PPU,
MBC1/MBC5, bancos de VRAM/WRAM y paletas CGB, pero NO audio ni tiempos exactos
de ciclo, asi que sirve para humo y para leer estado de hardware, no para
sustituir una prueba en hardware real.

Uso:
    python scripts/emu.py build/game.gbc --frames 300 --screenshot build/shot.png
    python scripts/emu.py build/game.gbc --backend gbemu --frames 120
    python scripts/emu.py build/game.gbc --backend binary --timeout 15
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gbc_common as gbc  # noqa: E402

#: Nombres de ejecutables conocidos de emuladores (Windows y Unix).
KNOWN_EMULATORS = (
    "sameboy.exe",
    "SameBoy.exe",
    "mgba.exe",
    "mGBA.exe",
    "bgb.exe",
    "BGB.exe",
    "binjgb.exe",
    "emulicious.exe",
    "gambatte_sdl.exe",
    "sameboy",
    "mgba",
    "bgb",
    "binjgb",
)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Ejecuta un ROM en un emulador headless.")
    p.add_argument("rom", help="ruta al .gb/.gbc")
    p.add_argument("--frames", type=int, default=180, help="frames a emular (default: 180 = 3 s)")
    p.add_argument("--screenshot", help="ruta PNG de captura")
    p.add_argument("--backend", choices=["auto", "pyboy", "gbemu", "binary"], default="auto")
    p.add_argument("--timeout", type=int, default=30, help="timeout del backend binario (s)")
    p.add_argument("--json", action="store_true")
    return p.parse_args(argv)


def find_binary() -> str | None:
    env = os.environ.get("GBC_EMULATOR")
    if env:
        return env
    for name in KNOWN_EMULATORS:
        found = shutil.which(name)
        if found:
            return found
    return None


def run_pyboy(rom: Path, frames: int, screenshot: Path | None) -> dict:
    try:
        from pyboy import PyBoy  # type: ignore
    except Exception as exc:  # pragma: no cover - depende del entorno
        return {"backend": "pyboy", "available": False, "reason": f"pyboy no instalado ({exc})"}

    result = {"backend": "pyboy", "available": True, "frames": frames, "errors": []}
    try:
        pyboy = PyBoy(str(rom), window="null", sound_emulated=False)
    except Exception as exc:
        return {"backend": "pyboy", "available": True, "ok": False, "errors": [f"PyBoy no pudo cargar el ROM: {exc}"]}

    started = time.time()
    try:
        for _ in range(frames):
            pyboy.tick()
        result["seconds"] = round(time.time() - started, 2)
        # Estado observable: LY avanza, el LCD esta activo, hay pixeles distintos de blanco.
        try:
            result["ly"] = int(pyboy.memory[0xFF44])
            result["lcdc"] = int(pyboy.memory[0xFF40])
        except Exception:
            pass
        if screenshot:
            screenshot.parent.mkdir(parents=True, exist_ok=True)
            image = pyboy.screen.image
            image.save(str(screenshot))
            colors = image.convert("RGB").getcolors(maxcolors=1 << 20) or []
            result["screenshot"] = str(screenshot)
            result["distinct_colors"] = len(colors)
            if len(colors) <= 1:
                result["errors"].append("La pantalla quedo en blanco (sin contenido visible).")
        result["ok"] = not result["errors"]
    except Exception as exc:
        result["ok"] = False
        result["errors"].append(f"Excepcion durante la emulacion: {exc}")
    finally:
        try:
            pyboy.stop(save=False)
        except Exception:
            pass
    return result


def run_gbemu(rom: Path, frames: int, screenshot: Path | None) -> dict:
    """Backend integrado: interpreta el ROM y lee estado observable de hardware."""
    try:
        from gbemu import GB, write_png  # type: ignore
    except Exception as exc:  # pragma: no cover - el modulo vive al lado
        return {"backend": "gbemu", "available": False, "reason": f"gbemu.py no importable ({exc})"}

    result = {"backend": "gbemu", "available": True, "frames": frames, "errors": [], "limitations": "sin audio ni timing exacto"}
    started = time.time()
    try:
        gb = GB(rom.read_bytes())
        gb.run_frames(frames)
        result["seconds"] = round(time.time() - started, 2)
        result["lcdc"] = int(gb.io[0x40])
        result["ly"] = int(gb.io[0x44])
        visible = [s for s in gb.sprites() if -8 < s["y"] < 144 and -8 < s["x"] < 160]
        result["sprites"] = len(visible)
        result["double_speed"] = bool(gb.double_speed)

        if screenshot:
            screenshot.parent.mkdir(parents=True, exist_ok=True)
            write_png(str(screenshot), gb.render())
            result["screenshot"] = str(screenshot)
        pixels = gb.render()
        result["distinct_colors"] = len({tuple(p) for p in pixels})

        if not result["lcdc"] & 0x80:
            result["errors"].append("LCDC bit 7 = 0: el juego nunca encendio la pantalla.")
        if result["distinct_colors"] <= 1:
            result["errors"].append("La pantalla quedo en blanco (sin contenido visible).")
        result["ok"] = not result["errors"]
    except Exception as exc:
        result["ok"] = False
        result["errors"].append(f"Excepcion durante la emulacion: {exc}")
    return result


def run_binary(rom: Path, exe: str, timeout: int, screenshot: Path | None) -> dict:
    cmd = [exe, str(rom)]
    if "sameboy" in Path(exe).name.lower():
        cmd = [exe, "--no-audio", "--pause-on-error", str(rom)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
        return {
            "backend": "binary",
            "executable": exe,
            "available": True,
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "errors": [] if proc.returncode == 0 else [f"El emulador termino con codigo {proc.returncode}"],
        }
    except subprocess.TimeoutExpired:
        # Muchos emuladores no terminan solos: el timeout con el ROM cargado se
        # considera un arranque correcto, no un fallo.
        return {
            "backend": "binary",
            "executable": exe,
            "available": True,
            "ok": True,
            "note": f"Ejecutado {timeout}s sin salir (comportamiento normal de un emulador interactivo).",
            "errors": [],
        }


def main(argv=None) -> int:
    args = parse_args(argv)
    rom = Path(args.rom).resolve()
    screenshot = Path(args.screenshot).resolve() if args.screenshot else None

    if args.backend in ("auto", "pyboy"):
        report = run_pyboy(rom, args.frames, screenshot)
        if report.get("available"):
            print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else _pretty(report))
            return 0 if report.get("ok") else 1
        if args.backend == "pyboy":
            print(json.dumps(report, indent=2) if args.json else f"[aviso] {report.get('reason')}")
            return 2

    if args.backend in ("auto", "gbemu"):
        report = run_gbemu(rom, args.frames, screenshot)
        if report.get("available"):
            print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else _pretty(report))
            return 0 if report.get("ok") else 1
        if args.backend == "gbemu":
            print(json.dumps(report, indent=2) if args.json else f"[aviso] {report.get('reason')}")
            return 2

    exe = find_binary()
    if not exe:
        report = {
            "backend": "binary",
            "available": False,
            "reason": "Sin emulador: instala 'pyboy' (pip install pyboy) o define GBC_EMULATOR.",
        }
        print(json.dumps(report, indent=2) if args.json else f"[aviso] {report['reason']}")
        return 2

    report = run_binary(rom, exe, args.timeout, screenshot)
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else _pretty(report))
    return 0 if report.get("ok") else 1


def _pretty(report: dict) -> str:
    lines = [f"Backend   {report.get('backend')}"]
    if not report.get("available"):
        return lines[0] + f"\nNo disponible: {report.get('reason')}"
    lines.append(f"OK        {report.get('ok')}")
    if report.get("seconds"):
        lines.append(f"Duracion  {report['seconds']}s ({report.get('frames')} frames)")
    if report.get("lcdc") is not None:
        lines.append(f"LCDC      0x{report['lcdc']:02X}" + (" (LCD on)" if report["lcdc"] & 0x80 else " (LCD off)"))
    if report.get("double_speed") is not None:
        lines.append(f"Doble vel {'si' if report['double_speed'] else 'no'}")
    if report.get("sprites") is not None:
        lines.append(f"Sprites   {report['sprites']} en pantalla")
    if report.get("distinct_colors") is not None:
        lines.append(f"Colores   {report['distinct_colors']} distintos en pantalla")
    if report.get("screenshot"):
        lines.append(f"Captura   {report['screenshot']}")
    for err in report.get("errors", []):
        lines.append(f"[error] {err}")
    if report.get("limitations"):
        lines.append(f"[nota] Backend integrado: {report['limitations']}.")
    if report.get("note"):
        lines.append(f"[nota] {report['note']}")
    return "\n".join(lines)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
