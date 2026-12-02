#!/usr/bin/env python3
"""
Guardia de arte: comprueba que los PNG de sprites y sus .c generados concuerdan
ANTES de compilar. Cierra a mano las trampas que cuestan una ronda entera de
build+captura:

  * `assets.py` no ejecuta `tools/gen_art.py`: si el generador es mas nuevo que
    el PNG, el arte es viejo y la ROM se recompila igual (capturas identicas).
  * `png2asset -sw/-sh` tiene que partir la hoja en la rejilla exacta; con el
    alto equivocado salen mas metasprites de los debidos y con contenido
    desplazado (p.ej. 192x120 con `-sh 32` da 24 en vez de 18).
  * Una celda de sprite mas alta que el presupuesto de OAM (8x8 por sprite)
    es imposible de pintar: 32x40 = 20 sprites, 40 maximo.

Uso:
    python scripts/art_guard.py <proyecto> [--json] [--strict]

Sale 0 si todo cuadra, 1 si hay algun problema (con el arreglo en la linea).
Solo libreria estandar: reutiliza el lector de PNG de `assets.py`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import assets as A  # noqa: E402
import gbc_common as gbc  # noqa: E402

#: Sprites de 8x8 que como mucho puede pintar el hardware a la vez.
OAM_SPRITES = 40
#: Sprites por celda de 8x8 segun el modo de png2asset.
MODE_SPRITES = {8: (8, 8), 16: (8, 16)}


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Valida PNGs de sprite, rejilla y metasprites.")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("--json", action="store_true", help="salida JSON")
    p.add_argument("--strict", action="store_true", help="los avisos tambien fallan")
    return p.parse_args(argv)


def _args_value(args: list, flag: str):
    """Valor de `-sw 32` en la lista de argumentos del manifiesto."""
    if flag in args:
        i = args.index(flag)
        if i + 1 < len(args):
            try:
                return int(args[i + 1])
            except ValueError:
                return None
    return None


def _sprite_mode(args: list) -> int:
    """8 o 16 sprites (`-spr8x16`). png2asset usa 8x8 por defecto."""
    return 16 if "-spr8x16" in args else 8


def _metasprites_count(c_path: Path) -> tuple[int | None, str]:
    """Numero de metasprites declarados en el .c y su nombre base."""
    text = c_path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"const metasprite_t\* const (\w+)_metasprites\[(\d+)\]", text)
    if m:
        return int(m.group(2)), m.group(1)
    m = re.search(r"const metasprite_t\* const (\w+)_metasprites\[\]", text)
    if m:
        return None, m.group(1)
    return None, ""


def _header_value(h_path: Path, name: str):
    if not h_path.exists():
        return None
    m = re.search(rf"#define {re.escape(name)}\s+(-?\d+)", h_path.read_text(encoding="utf-8", errors="replace"))
    return int(m.group(1)) if m else None


def _conversion_args(c_path: Path) -> str:
    """Linea `// Conversion args: ...` que png2asset deja en el .c."""
    try:
        for line in c_path.read_text(encoding="utf-8", errors="replace").splitlines()[:4]:
            if line.startswith("// Conversion args:"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return ""


def check_asset(project: Path, item: dict) -> list[dict]:
    """Problemas de un asset. Cada uno: {nivel, mensaje, arreglo}."""
    out: list[dict] = []
    src = project / item["src"]
    dst = project / item["out"]
    args = [str(a) for a in item.get("args", [])]
    name = src.name

    if not src.exists():
        out.append({"nivel": "error", "mensaje": f"{name}: no existe", "arreglo": "genera el PNG primero"})
        return out
    if not dst.exists():
        out.append({"nivel": "error", "mensaje": f"{name}: falta {item['out']}", "arreglo": "python scripts/assets.py <proyecto> --force"})
        return out

    # 1. el .c tiene que ser mas nuevo que el PNG
    if dst.stat().st_mtime < src.stat().st_mtime:
        out.append(
            {
                "nivel": "error",
                "mensaje": f"{name}: {dst.name} es mas viejo que el PNG",
                "arreglo": "python scripts/assets.py <proyecto> --force",
            }
        )

    # 2. el generador del proyecto no puede ser mas nuevo que el PNG
    gen = project / "tools" / "gen_art.py"
    if gen.exists() and src.stat().st_mtime < gen.stat().st_mtime:
        out.append(
            {
                "nivel": "error",
                "mensaje": f"{name} es mas viejo que tools/gen_art.py (arte viejo)",
                "arreglo": "python tools/gen_art.py && python scripts/assets.py <proyecto> --force",
            }
        )

    # 3. los argumentos del .c tienen que ser los del manifiesto
    conv = _conversion_args(dst)
    if conv:
        for flag in ("-sw", "-sh"):
            want = _args_value(args, flag)
            got = _args_value(conv.split(), flag)
            if want is not None and got is not None and want != got:
                out.append(
                    {
                        "nivel": "error",
                        "mensaje": f"{name}: {dst.name} se genero con {flag} {got} y el manifiesto dice {want}",
                        "arreglo": "python scripts/assets.py <proyecto> --force",
                    }
                )

    info = A.png_info(src)
    w, h = info["width"], info["height"]
    sw, sh = _args_value(args, "-sw"), _args_value(args, "-sh")
    n_meta, base = _metasprites_count(dst)

    if sw is None or sh is None:
        if sw or sh:
            out.append({"nivel": "error", "mensaje": f"{name}: -sw y -sh van juntos", "arreglo": "declara las dos"})
        return out

    # 4. la rejilla tiene que partir la hoja exacta
    if w % sw or h % sh:
        out.append(
            {
                "nivel": "error",
                "mensaje": f"{name}: la hoja {w}x{h} no es multiplo de {sw}x{sh}",
                "arreglo": f"usa -sw/-sh que dividan {w} y {h} (o recorta la hoja)",
            }
        )
        return out

    cols, rows = w // sw, h // sh
    expected = cols * rows
    if n_meta is not None and n_meta != expected:
        out.append(
            {
                "nivel": "error",
                "mensaje": f"{name}: {n_meta} metasprites en {dst.name} y la rejilla {cols}x{rows} da {expected}",
                "arreglo": f"revisa -sh (ahora {sh}); con el alto equivocado png2asset trocea de mas",
            }
        )

    # 5. cuantos sprites de 8x8 usa una celda y si cabe en OAM
    # Un tileset (-map) no son sprites: no gasta OAM ni tiene pivote.
    if n_meta is None:
        tiles = _header_value(dst.with_suffix(".h"), f"{src.stem}_TILE_COUNT")
        if tiles is None:
            out.append(
                {
                    "nivel": "aviso",
                    "mensaje": f"{name}: no encuentro {src.stem}_TILE_COUNT en el .h",
                    "arreglo": "revisa que png2asset lo haya generado (assets.py --force)",
                }
            )
        return out

    sx, sy = MODE_SPRITES[_sprite_mode(args)]
    per_cell = (sw // sx) * (sh // sy)
    if sh % sy:
        out.append(
            {
                "nivel": "error",
                "mensaje": f"{name}: -sh {sh} no es multiplo de {sy} (modo {sx}x{sy})",
                "arreglo": "ajusta -sh o el flag -spr8x16",
            }
        )
    if per_cell > OAM_SPRITES:
        out.append(
            {
                "nivel": "error",
                "mensaje": f"{name}: una celda de {sw}x{sh} son {per_cell} sprites; el hardware solo pinta {OAM_SPRITES}",
                "arreglo": "haz la celda mas pequena o reparte en dos metasprites",
            }
        )

    tiles = _header_value(dst.with_suffix(".h"), f"{base}_TILE_COUNT")
    pivot_x = _header_value(dst.with_suffix(".h"), f"{base}_PIVOT_X")
    pivot_y = _header_value(dst.with_suffix(".h"), f"{base}_PIVOT_Y")

    # 6. aviso: el pivote declarado no esta en el borde inferior del arte
    if pivot_y is not None and pivot_y != sh // 2:
        out.append(
            {
                "nivel": "aviso",
                "mensaje": f"{name}: pivote Y {pivot_y} != -sh/2 ({sh // 2}); mide el dibujo en el emulador",
                "arreglo": "comprueba los pies contra el suelo con una captura",
            }
        )

    return out


def _summary(project: Path, item: dict) -> str:
    src = project / item["src"]
    dst = project / item["out"]
    args = [str(a) for a in item.get("args", [])]
    info = A.png_info(src)
    w, h = info["width"], info["height"]
    sw, sh = _args_value(args, "-sw"), _args_value(args, "-sh")
    n_meta, base = _metasprites_count(dst)
    tiles = _header_value(dst.with_suffix(".h"), f"{base}_TILE_COUNT")
    if not sw or not sh:
        return f"{src.name} {w}x{h} (sin -sw/-sh)"
    cols, rows = w // sw, h // sh
    if n_meta is None:
        tiles = _header_value(dst.with_suffix(".h"), f"{src.stem}_TILE_COUNT")
        return f"{src.name} {w}x{h} -sw {sw} -sh {sh} -> {cols}x{rows} tiles | {dst.name}: tileset, {tiles} tiles"
    sx, sy = MODE_SPRITES[_sprite_mode(args)]
    return (
        f"{src.name} {w}x{h} -sw {sw} -sh {sh} -> {cols}x{rows} = {cols * rows} poses"
        f" | {dst.name}: {n_meta} metasprites | {tiles} tiles | {(sw // sx) * (sh // sy)} spr/celda"
    )


def main(argv=None) -> int:
    opt = parse_args(argv)
    project = Path(opt.project).resolve()
    manifest = A.load_manifest(project)
    items = manifest.get("png2asset", [])
    problems: list[dict] = []
    lines: list[str] = []

    for item in items:
        lines.append(_summary(project, item))
        problems += [dict(p, asset=item["src"]) for p in check_asset(project, item)]

    hard = [p for p in problems if p["nivel"] == "error"]
    soft = [p for p in problems if p["nivel"] == "aviso"]

    if opt.json:
        print(json.dumps({"assets": lines, "problems": problems}, indent=2, ensure_ascii=False))
    else:
        for line in lines:
            print(f"  {line}")
        for p in problems:
            print(f"  [{p['nivel']}] {p['mensaje']}")
            print(f"          -> {p['arreglo']}")
        if not items:
            print("  [aviso] assets.json sin entradas png2asset")
        veredicto = "OK" if not hard else f"FALLO ({len(hard)} problema(s))"
        print(f"ARTE: {veredicto}" + (f", {len(soft)} aviso(s)" if soft else ""))

    if hard:
        return 1
    if opt.strict and soft:
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
