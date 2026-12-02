#!/usr/bin/env python3
"""
Puerta de calidad de un proyecto GBC: compila, valida el ROM y (si hay emulador)
lo ejecuta unos frames.

Uso:
    python scripts/verify.py                      # compila + verifica
    python scripts/verify.py --no-build           # solo verifica el ROM existente
    python scripts/verify.py --strict             # cualquier warning rompe la build
    python scripts/verify.py --frames 600 --screenshot build/shot.png
    python scripts/verify.py --json
    python scripts/verify.py --brief              # solo fallos y resultado

Codigos de salida: 0 = todo OK, 1 = fallo, 2 = fallo solo en comprobaciones opcionales.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import gbc_common as gbc  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Verifica un proyecto GBC de extremo a extremo.")
    p.add_argument("project", nargs="?", default=".", help="directorio del proyecto")
    p.add_argument("--gbdk", help="raiz de GBDK")
    p.add_argument("--build-dir", default="build")
    p.add_argument("--no-build", action="store_true", help="no recompilar")
    p.add_argument("--clean", action="store_true", help="compilacion limpia (se pasa a build.py)")
    p.add_argument("--strict", action="store_true", help="los warnings del compilador son errores")
    p.add_argument("--frames", type=int, default=0, help="frames de emulacion (0 = saltar)")
    p.add_argument("--screenshot", help="PNG de captura del emulador")
    p.add_argument("--json", action="store_true")
    p.add_argument("--brief", action="store_true", help="solo fallos/avisos y resultado")
    return p.parse_args(argv)


def run_script(name: str, args: list[str]) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPTS / name), *args]
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace")


def main(argv=None) -> int:
    args = parse_args(argv)
    project_dir = Path(args.project).resolve()
    cfg = gbc.load_project(project_dir)
    build_dir = (project_dir / args.build_dir).resolve()
    rom = build_dir / Path(str(cfg.get("rom", "game.gbc"))).name

    checks: list[dict] = []
    hard_fail = False
    soft_fail = False

    def add(name: str, ok: bool, detail: str = "", hard: bool = True, note: str = "") -> None:
        nonlocal hard_fail, soft_fail
        entry = {"check": name, "ok": ok, "detail": detail, "hard": hard}
        if note:
            entry["note"] = note
        checks.append(entry)
        if not ok:
            if hard:
                hard_fail = True
            else:
                soft_fail = True

    # 1. Build -------------------------------------------------------------
    if args.no_build:
        add("build", rom.is_file(), "se reutiliza el ROM existente")
    else:
        build_args = [str(project_dir), "--build-dir", args.build_dir, "--json"]
        if args.clean:
            build_args.append("--clean")
        proc = run_script("build.py", build_args)
        ok = proc.returncode == 0 and rom.is_file()
        add("build", ok, "" if ok else (proc.stderr or proc.stdout).strip()[-800:])

    # 1b. Assets y tiles ---------------------------------------------------
    # assets.py valida dimensiones y colores de cada PNG; check_gfx.py compara
    # byte a byte el .c de png2asset con el PNG. Ambas corren sin emulador y
    # atrapan el fallo clasico: arte regenerado sin reconvertir.
    if (project_dir / "assets.json").is_file():
        proc = run_script("assets.py", [str(project_dir), "--check", "--json"])
        problems = []
        if proc.stdout.strip():
            try:
                problems = json.loads(proc.stdout).get("problems", [])
            except (json.JSONDecodeError, AttributeError):
                problems = []
        ok = proc.returncode == 0
        add("assets_png", ok, "; ".join(problems[:3]) if problems else ("PNGs validos" if ok else (proc.stderr or "").strip()[-400:]))

        proc = run_script("check_gfx.py", [str(project_dir), "--json"])
        detail = ""
        ok = proc.returncode == 0
        if proc.stdout.strip():
            try:
                payload = json.loads(proc.stdout)
                results = payload.get("results", payload)
                bad = [f"{r['asset']}: {r['problems'][0]}" for r in results if not r["ok"]]
                total = sum(r.get("tiles", 0) for r in results if r["ok"])
                detail = "; ".join(bad[:3]) if bad else f"{total} tiles iguales al PNG"
            except (json.JSONDecodeError, AttributeError):
                detail = (proc.stdout or proc.stderr).strip()[-400:]
        add("tiles_vs_png", ok, detail)

    if not rom.is_file():
        return _report(checks, args.json, rom, args.brief)

    # 2. Header ------------------------------------------------------------
    data, header = gbc.read_rom(rom)
    add("logo_nintendo", header.logo_ok, "0x104-0x133")
    add(
        "checksum_header",
        gbc.header_checksum(data) == header.header_checksum,
        f"0x{header.header_checksum:02X}",
    )
    add(
        "checksum_global",
        gbc.global_checksum(data) == header.global_checksum,
        f"0x{header.global_checksum:04X}",
    )
    add(
        "tamano_declarado",
        header.size == header.expected_size,
        f"{header.size} B vs {header.expected_size} B",
    )

    cgb_cfg = str(cfg.get("cgb", "only")).lower()
    if cgb_cfg in ("only", "cgb-only", "exclusive", "compat", "compatible", "both", "dmg-compat"):
        add(
            "flag_cgb",
            header.cgb_flag in (0x80, 0xC0),
            f"0x{header.cgb_flag:02X} ({header.cgb_label})",
        )
    if cgb_cfg in ("only", "cgb-only", "exclusive"):
        add("cgb_only", header.cgb_flag == 0xC0, f"0x{header.cgb_flag:02X}")

    mbc_cfg = gbc.mbc_byte(cfg.get("mbc", "mbc5+ram+batt"))
    add(
        "mbc",
        header.cartridge_type == mbc_cfg,
        f"0x{header.cartridge_type:02X} ({header.cartridge_name}) esperado 0x{mbc_cfg:02X}",
    )

    ram_cfg = int(cfg.get("ram_banks", 4) or 0)
    if ram_cfg:
        add(
            "ram_cartucho",
            header.ram_banks >= ram_cfg,
            f"{header.ram_banks} bancos declarados, {ram_cfg} configurados",
            hard=False,
        )

    # 3. Ocupacion por banco ----------------------------------------------
    usage = gbc.bank_usage(data)
    full = [i for i, used in enumerate(usage) if used >= 0x4000]
    add("bancos_no_llenos", not full, f"bancos llenos: {full}" if full else "")
    near = [(i, round(100.0 * used / 0x4000, 1)) for i, used in enumerate(usage) if 0.95 <= used / 0x4000 < 1.0]
    add("margen_bancos", not near, f"bancos al >=95%: {near}" if near else "", hard=False)

    # 4. romusage (si hay .noi) -------------------------------------------
    noi = rom.with_suffix(".noi")
    if noi.is_file():
        try:
            sdk = gbc.Sdk(Path(args.gbdk).resolve()) if args.gbdk else gbc.Sdk(gbc.find_gbdk(project_dir))
            res = gbc.run([sdk.tool("romusage"), noi, "-sJ", "-Q"])
            if res.ok:
                parsed = json.loads(res.out)
                regions = len(parsed.get("banks", []))
                add("romusage", True, f"{regions} regiones analizadas")
        except Exception as exc:  # noqa: BLE001 - la verificacion no debe romperse
            add("romusage", False, f"no se pudo analizar: {exc}", hard=False)

    # 5. Warnings del compilador ------------------------------------------
    report_path = build_dir / "build_report.json"
    warnings: list[str] = []
    if report_path.is_file():
        try:
            warnings = json.loads(report_path.read_text(encoding="utf-8")).get("warnings", [])
        except json.JSONDecodeError:
            pass
    add("sin_warnings", not warnings, "; ".join(warnings[:3]), hard=args.strict)

    # 5b. VRAM fuera del VBlank -------------------------------------------
    # gbemu acepta escrituras a VRAM en cualquier momento; el hardware no. Un
    # juego que pinta en mitad del frame se ve bien aqui y sale corrupto en
    # consola, asi que esto se comprueba aparte (fallo blando: avisa, no bloquea).
    proc = run_script("check_vram.py", [str(rom), "--frames", "240", "--json"])
    vram = {}
    if proc.stdout.strip():
        try:
            vram = json.loads(proc.stdout)
        except json.JSONDecodeError:
            vram = {}
    if vram.get("pixeles_totales"):
        ok = proc.returncode == 0
        detail = (
            f"{vram.get('pixeles_distintos')} px distintos, "
            f"{vram.get('escrituras_ilegales')} escrituras fuera de VBlank"
        )
        add("vram_vblank", ok, detail, hard=False,
            note="0 escrituras = la VRAM solo se toca cuando el PPU lo permite")

    # 6. Emulador (opcional) ----------------------------------------------
    if args.frames > 0:
        emu_args = [str(rom), "--frames", str(args.frames), "--json"]
        if args.screenshot:
            shot = Path(args.screenshot)
            if not shot.is_absolute():
                shot = project_dir / shot
            emu_args += ["--screenshot", str(shot.resolve())]
        proc = run_script("emu.py", emu_args)
        emu_report = {}
        if proc.stdout.strip():
            try:
                emu_report = json.loads(proc.stdout)
            except json.JSONDecodeError:
                emu_report = {}
        if emu_report.get("available") is False:
            add("emulador", False, emu_report.get("reason", "no disponible"), hard=False)
        else:
            parts = []
            emu_errors = emu_report.get("errors", [])
            if emu_errors:
                parts.append("; ".join(emu_errors))
            lcdc = emu_report.get("lcdc")
            if lcdc is not None:
                parts.append(f"LCDC 0x{lcdc:02X}")
            if emu_report.get("double_speed"):
                parts.append("doble velocidad")
            sprites = emu_report.get("sprites")
            if sprites is not None:
                parts.append(f"{sprites} sprites")
            colors = emu_report.get("distinct_colors")
            if colors is not None:
                parts.append(f"{colors} colores")
            shot = emu_report.get("screenshot")
            if shot:
                parts.append(f"captura: {shot}")
            detail = " | ".join(parts)
            backend = emu_report.get("backend") or "?"
            note = ""
            limits = emu_report.get("limitations")
            if limits:
                note = (
                    f"{backend} no es ciclo-exacto ({limits}): este chequeo cubre "
                    "LCD, OAM, paletas y doble velocidad; para timing y audio usa "
                    "PyBoy o hardware real"
                )
            add("emulador", bool(emu_report.get("ok")), f"{backend}: {detail}".strip(),
                hard=True, note=note)

    return _report(checks, args.json, rom, args.brief)


def _report(checks: list[dict], as_json: bool, rom: Path, brief: bool = False) -> int:
    hard_fail = any(not c["ok"] and c["hard"] for c in checks)
    soft_fail = any(not c["ok"] and not c["hard"] for c in checks)

    if as_json:
        print(
            json.dumps(
                {
                    "rom": str(rom),
                    "ok": not hard_fail,
                    "hard_fail": hard_fail,
                    "soft_fail": soft_fail,
                    "checks": checks,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    elif brief:
        # Modo compacto: el flujo normal solo necesita saber si algo fallo.
        for c in checks:
            if c["ok"]:
                continue
            mark = "FALLO" if c["hard"] else "AVISO"
            detail = f": {c['detail']}" if c["detail"] else ""
            print(f"  [{mark}] {c['check']}{detail}")
            if c.get("note"):
                print(f"          nota: {c['note']}")
    else:
        print(f"Verificacion de {rom.name}:")
        for c in checks:
            mark = "OK  " if c["ok"] else ("FALLO" if c["hard"] else "AVISO")
            detail = f"  ({c['detail']})" if c["detail"] else ""
            print(f"  [{mark}] {c['check']}{detail}")
            if c.get("note"):
                print(f"          nota: {c['note']}")
    if not as_json:
        if not brief:
            print()
        if hard_fail:
            print("RESULTADO: FALLO")
        elif soft_fail:
            print("RESULTADO: OK con avisos")
        else:
            print("RESULTADO: OK")

    return 1 if hard_fail else (2 if soft_fail else 0)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
