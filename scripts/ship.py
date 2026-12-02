#!/usr/bin/env python3
"""
Un tiro y sin historias: arte -> assets -> build -> graficos -> verificacion.

Existe porque el orden importa y equivocarse sale caro: `assets.py --force`
recompila el PNG que haya, asi que si `tools/gen_art.py` no se ejecuto antes se
recompila el arte viejo y se depura un fantasma (el sintoma es una ROM que no
cambia ni un pixel). Aqui el orden esta escrito una vez y no se puede olvidar.

Para cuando llegas al final: ROM recien compilada, tiles comprobados y el juego
arrancando 90 frames sin cuelgues. No sustituye a mirar una captura.

Uso:
    python scripts/ship.py <proyecto> [--frames 90] [--json]

Codigo de salida 0 si todos los pasos pasan.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gbc_common as gbc  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent
_PY = sys.executable


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Arte, build, graficos y verificacion en orden.")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("--frames", type=int, default=90)
    p.add_argument("--json", action="store_true")
    p.add_argument("--brief", action="store_true", help="solo el resumen (por defecto ya es breve)")
    return p.parse_args(argv)


def run_step(cmd: list[str], cwd: Path) -> tuple[int, str]:
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _last(text: str, n: int = 12) -> list[str]:
    lines = [l for l in text.splitlines() if l.strip()]
    return lines[-n:]


def step_gen_art(project: Path) -> tuple[int, str]:
    gen = project / "tools" / "gen_art.py"
    if not gen.exists():
        return 0, "  (sin tools/gen_art.py: el arte ya esta en disco)"
    return run_step([_PY, str(gen)], project)


def step_assets(project: Path) -> tuple[int, str]:
    return run_step([_PY, str(SCRIPTS / "assets.py"), str(project), "--force"], project)


def step_art_guard(project: Path) -> tuple[int, str]:
    return run_step([_PY, str(SCRIPTS / "art_guard.py"), str(project)], project)


def step_frames(project: Path) -> tuple[int, str]:
    return run_step([_PY, str(SCRIPTS / "frame_report.py"), str(project)], project)


def step_build(project: Path) -> tuple[int, str]:
    return run_step([_PY, str(SCRIPTS / "build.py"), str(project)], project)


def step_gfx(project: Path) -> tuple[int, str]:
    return run_step([_PY, str(SCRIPTS / "check_gfx.py"), str(project), "--brief"], project)


def step_verify(project: Path, frames: int) -> tuple[int, str]:
    return run_step([_PY, str(SCRIPTS / "verify.py"), str(project), "--frames", str(frames), "--brief"], project)


# nombre, funcion, pista de arreglo
STEPS = [
    ("arte", lambda p, f: step_gen_art(p), "python tools/gen_art.py  (arte viejo: no se recompilo el PNG)"),
    ("assets", lambda p, f: step_assets(p), "python scripts/assets.py <proyecto> --force"),
    ("arte-qa", lambda p, f: step_art_guard(p), "mira el detalle de art_guard.py (celda, -sh, OAM)"),
    ("frames", lambda p, f: step_frames(p), "mira el detalle de frame_report.py (celda, pivote, pies)"),
    ("build", lambda p, f: step_build(p), "revisa el primer error de lcc del log"),
    ("gfx", lambda p, f: step_gfx(p), "python scripts/check_gfx.py <proyecto> para el detalle"),
    ("verify", lambda p, f: step_verify(p, f), "python scripts/verify.py <proyecto> --frames <n> sin --brief"),
]


def _rom_digest(project: Path, build_log: str) -> dict:
    rom = project / "build" / "red-rush.gbc"
    if not rom.exists():
        cands = sorted((project / "build").glob("*.gbc"))
        rom = cands[0] if cands else rom
    digest: dict = {"rom": str(rom.relative_to(project)) if rom.exists() else None}
    if rom.exists():
        digest["bytes"] = rom.stat().st_size
    m = re.search(r"(\d[\d,]*)\s+bytes\s*\|\s*(\d+)\s+bancos", build_log)
    if m:
        digest["bancos"] = int(m.group(2))
    m = re.search(r"checksum\s+(0x[0-9A-Fa-f]+)", build_log)
    if m:
        digest["checksum"] = m.group(1)
    m = re.search(r"banco 00 \[[^\]]*\]\s*(\d+)/(\d+)", build_log)
    if m:
        digest["uso_banco0"] = f"{int(m.group(1)) * 100 // int(m.group(2))}%"
    return digest


def main(argv=None) -> int:
    opt = parse_args(argv)
    project = Path(opt.project).resolve()
    if not (project / "assets.json").exists() and not (project / "project.json").exists():
        raise gbc.GBCError(f"{project} no parece un proyecto (falta assets.json/project.json)")

    t0 = time.time()
    resultados = []
    build_log = ""
    for nombre, fn, pista in STEPS:
        code, out = fn(project, opt.frames)
        resultados.append({"paso": nombre, "ok": code == 0, "codigo": code})
        if nombre == "build":
            build_log = out
        if code != 0:
            if not opt.json:
                print(f"[FALLO] {nombre} (codigo {code})")
                for line in _last(out):
                    print(f"    {line}")
                print(f"  -> {pista}")
            else:
                print(json.dumps({"resultados": resultados, "fallo": nombre, "salida": _last(out, 20)}, indent=2, ensure_ascii=False))
            return 1

    digest = _rom_digest(project, build_log)
    ok = True
    if opt.json:
        print(json.dumps({"resultados": resultados, "rom": digest, "segundos": round(time.time() - t0, 1)}, indent=2, ensure_ascii=False))
        return 0

    print("PASOS: " + " | ".join(f"{r['paso']} OK" for r in resultados))
    if digest.get("rom"):
        linea = f"ROM   {digest['rom']}  {digest.get('bytes', 0):,} B"
        if "bancos" in digest:
            linea += f" | {digest['bancos']} bancos"
        if "checksum" in digest:
            linea += f" | checksum {digest['checksum']}"
        if "uso_banco0" in digest:
            linea += f" | banco 0 al {digest['uso_banco0']}"
        print(linea)
    print(f"RESULTADO: {'OK' if ok else 'FALLO'}  ({time.time() - t0:.1f}s)")
    print("[aviso] esto no mira pixeles: falta una captura revisada antes de dar nada por bueno")
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
