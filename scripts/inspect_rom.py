#!/usr/bin/env python3
"""
Inspecciona un ROM de Game Boy / Game Boy Color: header, bancos, checksums,
espacio libre y (si existe el .noi) el desglose de areas de romusage.

Uso:
    python scripts/inspect_rom.py build/game.gbc
    python scripts/inspect_rom.py build/game.gbc --json
    python scripts/inspect_rom.py build/game.gbc --areas
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gbc_common as gbc  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Analiza un ROM de Game Boy Color.")
    p.add_argument("rom", help="ruta al .gb/.gbc")
    p.add_argument("--gbdk", help="raiz de GBDK para romusage")
    p.add_argument("--json", action="store_true", help="salida JSON")
    p.add_argument("--areas", action="store_true", help="incluye areas de romusage (-a)")
    p.add_argument("--graph", action="store_true", help="grafico por banco de romusage (-g)")
    return p.parse_args(argv)


def romusage_report(rom: Path, args) -> dict | None:
    """Ejecuta romusage sobre el .noi (areas) y devuelve un resumen."""
    noi = rom.with_suffix(".noi")
    if not noi.is_file():
        return None
    try:
        sdk = gbc.Sdk(Path(args.gbdk).resolve()) if args.gbdk else gbc.Sdk(gbc.find_gbdk(rom.parent))
        tool = sdk.tool("romusage")
    except gbc.GBCError:
        return None

    cmd = [tool, noi, "-sJ", "-Q"]
    res = gbc.run(cmd)
    if not res.ok:
        return None
    try:
        parsed = json.loads(res.out)
    except json.JSONDecodeError:
        return None

    regions = {}
    for bank in parsed.get("banks", []):
        name = bank.get("name", "?")
        regions[name] = {
            "used": int(bank.get("used", 0)),
            "size": int(bank.get("size", 0)),
            "free": int(bank.get("free", 0)),
            "used_percent": float(bank.get("usedPercent", 0)),
        }
    return regions


def main(argv=None) -> int:
    args = parse_args(argv)
    rom = Path(args.rom).resolve()
    data, header = gbc.read_rom(rom)
    usage = gbc.bank_usage(data)
    regions = romusage_report(rom, args)

    payload = {
        "header": header.to_dict(),
        "bank_usage": usage,
        "regions": regions,
        "diagnostics": header.diagnostics,
    }

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if not header.diagnostics else 2

    print(f"ROM        {rom}")
    print(f"Tamano     {header.size:,} B ({header.rom_banks} bancos de 16 KiB)")
    print(f"Titulo     '{header.title}'")
    print(f"CGB        0x{header.cgb_flag:02X} -> {header.cgb_label}")
    print(f"Cartucho   0x{header.cartridge_type:02X} -> {header.cartridge_name}")
    print(f"ROM size   0x{header.rom_size_code:02X} -> {header.rom_banks} bancos")
    print(f"RAM size   0x{header.ram_size_code:02X} -> {header.ram_kib} KiB ({header.ram_banks} bancos)")
    print(f"Checksums  header 0x{header.header_checksum:02X} | global 0x{header.global_checksum:04X}")
    print(f"Logo       {'OK' if header.logo_ok else 'INVALIDO'}")

    print()
    print("Ocupacion aproximada por banco (bytes no-0xFF):")
    for i, used in enumerate(usage):
        if used == 0:
            continue
        pct = 100.0 * used / 0x4000
        bar = "#" * int(round(pct / 5)) + "." * (20 - int(round(pct / 5)))
        note = ""
        if pct >= 99.0:
            note = "  <-- lleno"
        elif pct >= 90.0:
            note = "  <-- casi lleno"
        print(f"  {i:03d} [{bar}] {used:5d}/16384 B ({pct:5.1f}%){note}")

    if regions:
        print()
        print("Areas segun romusage (top 15 por uso):")
        for name, info in sorted(regions.items(), key=lambda kv: -kv[1]["used"])[:15]:
            print(
                f"  {name:<10} {info['used']:6d}/{info['size']:<6d} "
                f"({info['used_percent']:5.1f}%) libre {info['free']:6d}"
            )

    if header.diagnostics:
        print()
        print("Diagnostico:")
        for d in header.diagnostics:
            print(f"  - {d}")
        return 2

    print()
    print("Sin problemas detectados en el header.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
