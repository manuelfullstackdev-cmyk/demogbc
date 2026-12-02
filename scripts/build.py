#!/usr/bin/env python3
"""
Compila un proyecto Game Boy Color con GBDK (lcc) y reporta el uso de ROM/RAM.

Uso:
    python scripts/build.py [ruta_proyecto] [opciones]

Ejemplos:
    python scripts/build.py
    python scripts/build.py templates/gbc-game --profile size
    python scripts/build.py --clean --verbose
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gbc_common as gbc  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="Compila un ROM de Game Boy Color con GBDK.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("project", nargs="?", default=".", help="directorio del proyecto (default: .)")
    p.add_argument("--gbdk", help="raiz de GBDK (default: GBDK_HOME o autodeteccion)")
    p.add_argument("--profile", choices=["speed", "size", "balanced"], help="perfil de optimizacion")
    p.add_argument("--clean", action="store_true", help="borra build/ antes de compilar")
    p.add_argument("--verbose", "-v", action="store_true", help="muestra la linea de lcc y su salida")
    p.add_argument("--keep-temps", action="store_true", help="conserva .asm/.lst intermedios")
    p.add_argument("--build-dir", default="build", help="directorio de salida (default: build)")
    p.add_argument("--json", action="store_true", help="emite el informe en JSON")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    project_dir = Path(args.project).resolve()
    if not project_dir.is_dir():
        gbc.fail(f"El proyecto {project_dir} no existe")

    cfg = gbc.load_project(project_dir)
    if args.profile:
        cfg["profile"] = args.profile

    sdk_root = Path(args.gbdk).expanduser().resolve() if args.gbdk else None
    sdk = gbc.Sdk(sdk_root) if sdk_root else gbc.Sdk(gbc.find_gbdk(project_dir))
    lcc = sdk.tool("lcc")

    sources = gbc.project_sources(cfg, project_dir)
    if not sources:
        gbc.fail(
            "No hay fuentes .c/.s. Revisa 'sources' en project.json "
            f"(buscado en {cfg.get('sources')})."
        )

    build_dir = (project_dir / args.build_dir).resolve()
    if args.clean and build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)

    rom_name = Path(str(cfg.get("rom", "game.gbc"))).name
    rom_path = build_dir / rom_name

    flags, meta = gbc.build_lcc_flags(cfg, project_dir)
    if args.keep_temps:
        flags = [f for f in flags if f != "-Wl-j"]

    cmd = [lcc, *flags, "-o", rom_path, *sources]
    if not args.keep_temps:
        cmd.insert(1, "-tempdir=" + str(build_dir / ".tmp"))
        (build_dir / ".tmp").mkdir(exist_ok=True)

    started = time.time()
    result = gbc.run(cmd, cwd=project_dir, timeout=900)
    elapsed = time.time() - started

    if args.verbose:
        print(" ".join(str(c) for c in cmd))
        print(result.out)
        print(result.err)

    if not result.ok or not rom_path.is_file():
        print(result.tail(60), file=sys.stderr)
        gbc.fail("La compilacion fallo")

    _, header = gbc.read_rom(rom_path)
    usage = gbc.bank_usage(rom_path.read_bytes())

    report = {
        "ok": True,
        "rom": str(rom_path),
        "size": header.size,
        "banks": header.rom_banks,
        "header": header.to_dict(),
        "config": meta,
        "seconds": round(elapsed, 2),
        "bank_usage": usage,
        "warnings": [],
    }

    # Diagnostico de compilacion: warnings de sdcc no deben pasar inadvertidos.
    for line in (result.out + "\n" + result.err).splitlines():
        low = line.lower()
        if "warning" in low or "error" in low:
            report["warnings"].append(line.strip())

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    print(f"ROM   {rom_path}")
    print(f"      {header.size:,} bytes | {header.rom_banks} bancos | {header.cartridge_name} | {header.cgb_label}")
    print(f"      titulo '{header.title}' | checksum 0x{header.header_checksum:02X} | {elapsed:.1f}s")

    # Resumen compacto de ocupacion por banco (solo bancos con contenido).
    used_banks = [(i, u) for i, u in enumerate(usage) if u > 0]
    for i, used in used_banks:
        pct = 100.0 * used / 0x4000
        bar = "#" * int(pct / 5) + "." * (20 - int(pct / 5))
        print(f"      banco {i:02d} [{bar}] {used:5d}/16384 B ({pct:4.1f}%)")

    if header.diagnostics:
        for d in header.diagnostics:
            print(f"[aviso] {d}")

    for line in report["warnings"]:
        print(f"[compilador] {line}")

    (build_dir / "build_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
