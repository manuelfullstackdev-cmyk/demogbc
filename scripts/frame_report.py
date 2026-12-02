#!/usr/bin/env python3
"""
Informe de frames: dice, sin emulador ni capturas, como queda cada pose dentro
de su celda y donde caen los pies respecto al ancla del metasprite.

Es el numero que se suele descubrir a base de capturas: `move_metasprite()`
dibuja los `METASPR_ITEM(dy, dx, tile, prop)` encadenados a partir del ancla,
asi que la ultima fila del arte NO esta en `-sh/2` sino en:

    fila_ultimo_px - pivot_y + corrimiento_de_dibujo

Comparado con `PLAYER_FEET` de `src/game.h` dice si el heroe cuadra con el
suelo, flota o se hunde. Tambien marca las celdas cuyo contenido toca el borde
izquierdo, derecho o superior: es la senal de que el recorte se sale de la
celda y png2asset no puede guardar lo que no cabe.

Uso:
    python scripts/frame_report.py <proyecto> [--asset hero] [--json]

Requiere Pillow solo para el bbox del PNG; sin Pillow informa de los sprites.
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

try:  # Pillow es opcional: solo hace falta para mirar los pixeles del PNG
    from PIL import Image
except Exception:  # pragma: no cover - entorno sin Pillow
    Image = None

ITEM_RE = re.compile(r"METASPR_ITEM\(\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(\d+)")
BLOCK_RE = re.compile(r"const metasprite_t (\w+_metasprite\d+)\[\]\s*=\s*\{(.*?)\};", re.S)
TABLE_RE = re.compile(r"const metasprite_t\* const \w+_metasprites(?:\[\d*\])?\s*=\s*\{(.*?)\};", re.S)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Informe de celdas, pivote y pies por frame.")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("--asset", help="solo este PNG (nombre de fichero o prefijo)")
    p.add_argument("--pies", default="PLAYER_FEET", help="define de la planta en src/game.h")
    p.add_argument("--draw", default="HERO_DRAW_DY", help="define del corrimiento de dibujo")
    p.add_argument("--pies-asset", default="hero", help="solo este PNG se compara con la planta")
    p.add_argument("--json", action="store_true")
    return p.parse_args(argv)


def _header(h_path: Path, name: str):
    if not h_path.exists():
        return None
    m = re.search(rf"#define {re.escape(name)}\s+(-?\d+)", h_path.read_text(encoding="utf-8", errors="replace"))
    return int(m.group(1)) if m else None


def _define(game_h: Path, name: str):
    if not name or not game_h.exists():
        return None
    m = re.search(rf"#define\s+{re.escape(name)}\s+\(?\s*(-?\d+)\s*\)?", game_h.read_text(encoding="utf-8", errors="replace"))
    return int(m.group(1)) if m else None


def sprite_extents(c_path: Path) -> dict:
    """Caja de cada `_metaspriteN` en px absolutos respecto al ancla.

    Ojo con el orden: `struct metasprite_t { int8_t dy, dx; }` y
    `METASPR_ITEM(dy, dx, dtile, prop)`. Los dos primeros numeros son DY, DX.
    """
    text = c_path.read_text(encoding="utf-8", errors="replace")
    table = TABLE_RE.search(text)
    frames = [f.strip() for f in table.group(1).split(",")] if table else []
    boxes: dict = {}
    for name, body in BLOCK_RE.findall(text):
        x = y = 0
        xs, ys = [], []
        for dy, dx, _tile in ITEM_RE.findall(body):
            y += int(dy)
            x += int(dx)
            xs.append(x)
            ys.append(y)
        if xs:
            boxes[name] = {
                "x0": min(xs),
                "x1": max(xs) + 8,
                "y0": min(ys),
                "y1": max(ys) + 8,
                "sprites": len(xs),
            }
    order = [n for n in frames if n in boxes] or list(boxes)
    return {"order": order, "boxes": boxes}


def cell_bbox(png: Path, sw: int, sh: int, index: int, cols: int) -> dict | None:
    """Caja del contenido (indice de paleta != 0) dentro de la celda."""
    if Image is None:
        return None
    img = Image.open(png)
    if img.mode != "P":
        return None
    col, row = index % cols, index // cols
    crop = img.crop((col * sw, row * sh, col * sw + sw, row * sh + sh))
    data = crop.tobytes()
    xs, ys = [], []
    for py in range(sh):
        base = py * sw
        for px in range(sw):
            if data[base + px]:
                xs.append(px)
                ys.append(py)
    if not xs:
        return {"empty": True, "w": 0, "h": 0, "bbox": None, "edges": []}
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    edges = []
    if x0 == 0:
        edges.append("izq")
    if x1 == sw - 1:
        edges.append("der")
    if y0 == 0:
        edges.append("arriba")
    return {
        "empty": False,
        "w": x1 - x0 + 1,
        "h": y1 - y0 + 1,
        "bbox": [x0, y0, x1, y1],
        "edges": edges,
    }


def report_asset(project: Path, item: dict, only: str | None) -> dict | None:
    src = project / item["src"]
    dst = project / item["out"]
    if only and only not in (src.name, src.stem):
        return None
    if not src.exists() or not dst.exists():
        return {"asset": src.name, "error": "falta el PNG o el .c (corre assets.py --force)"}

    args = [str(a) for a in item.get("args", [])]
    sw = int(args[args.index("-sw") + 1]) if "-sw" in args else None
    sh = int(args[args.index("-sh") + 1]) if "-sh" in args else None
    if not sw or not sh:
        return None

    text = dst.read_text(encoding="utf-8", errors="replace")
    base = re.search(r"const metasprite_t\* const (\w+)_metasprites", text)
    info = A.png_info(src)
    h_path = dst.with_suffix(".h")

    # Tileset: no hay metasprites, solo tiles sueltos (-map / -tiles_only)
    if not base:
        return {
            "asset": src.name,
            "out": dst.name,
            "tileset": True,
            "tiles": _header(h_path, f"{src.stem}_TILE_COUNT"),
        }

    base = base.group(1)
    pivot_x = _header(h_path, f"{base}_PIVOT_X")
    pivot_y = _header(h_path, f"{base}_PIVOT_Y")
    cols = info["width"] // sw

    ext = sprite_extents(dst)
    frames = []
    for i, name in enumerate(ext["order"]):
        box = ext["boxes"][name]
        cell = cell_bbox(src, sw, sh, i, cols)
        estado = "ok"
        if cell and not cell["empty"] and cell["edges"]:
            estado = "borde " + "/".join(cell["edges"])
        frames.append(
            {
                "frame": i,
                "metasprite": name,
                "sprites": box["sprites"],
                "x": [box["x0"], box["x1"]],
                "y": [box["y0"], box["y1"]],
                "ancho": box["x1"] - box["x0"],
                "alto": box["y1"] - box["y0"],
                "celda": cell,
                "estado": estado,
            }
        )

    bottoms = {f["y"][1] for f in frames}
    ultimo_px = None
    if pivot_y is not None:
        # ultima fila con pixeles de la hoja (todas las poses estan abajo)
        last_rows = [f["celda"]["bbox"][3] for f in frames if f["celda"] and not f["celda"]["empty"]]
        if last_rows:
            ultimo_px = max(last_rows) - pivot_y
    return {
        "asset": src.name,
        "out": dst.name,
        "celda": [sw, sh],
        "rejilla": [cols, info["height"] // sh],
        "pivote": [pivot_x, pivot_y],
        "caja_sprites": [min(f["y"][0] for f in frames), max(bottoms)] if frames else None,
        "ultimo_px": ultimo_px,
        "frames": frames,
    }


def _pies(rep: dict, game_h: Path, pies_name: str, draw_name: str) -> dict | None:
    """Compara donde queda dibujada la planta con PLAYER_FEET."""
    pies = _define(game_h, pies_name)
    draw = _define(game_h, draw_name) or 0
    ultimo = rep["ultimo_px"]
    if pies is None or ultimo is None:
        return None
    dibujado = ultimo + draw
    return {"pies_define": pies, "draw": draw, "ultimo_px": ultimo, "dibujado": dibujado, "desfase": dibujado - pies}


def _es_heroe(rep: dict, asset: str) -> bool:
    return asset in rep["asset"]


def main(argv=None) -> int:
    opt = parse_args(argv)
    project = Path(opt.project).resolve()
    game_h = project / "src" / "game.h"
    manifest = A.load_manifest(project)
    reports = [r for r in (report_asset(project, item, opt.asset) for item in manifest.get("png2asset", [])) if r]

    if not reports:
        print("[aviso] no hay assets de sprite con -sw/-sh que informar")
        return 0

    if opt.json:
        out = []
        for rep in reports:
            rep = dict(rep)
            if not rep.get("tileset") and "frames" in rep and _es_heroe(rep, opt.pies_asset):
                rep["pies"] = _pies(rep, game_h, opt.pies, opt.draw)
            out.append(rep)
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0

    if Image is None:
        print("[aviso] sin Pillow: no se revisan los pixeles de la celda (solo sprites)")

    clipped = 0
    mal_pies = 0
    for rep in reports:
        if "error" in rep:
            print(f"[error] {rep['asset']}: {rep['error']}")
            return 1
        if rep.get("tileset"):
            print(f"{rep['asset']}  tileset de {rep['tiles']} tiles (sin metasprites)")
            continue
        sw, sh = rep["celda"]
        cols, rows = rep["rejilla"]
        print(f"{rep['asset']}  celda {sw}x{sh}  rejilla {cols}x{rows}  pivote declarado {rep['pivote']}")
        print(f"  {'fr':>3} {'spr':>3}  {'ancho':>5} {'alto':>4}  {'y(ancla)':>12}  {'px en celda':>11}  estado")
        for f in rep["frames"]:
            px = "-"
            if f["celda"] and not f["celda"]["empty"]:
                px = f"{f['celda']['w']}x{f['celda']['h']}"
            print(
                f"  {f['frame']:>3} {f['sprites']:>3}  {f['ancho']:>5} {f['alto']:>4}  "
                f"{f['y'][0]:>5}..{f['y'][1]:<6}  {px:>11}  {f['estado']}"
            )
            if f["estado"].startswith("borde") and sw > 8:
                clipped += 1
        pies = _pies(rep, game_h, opt.pies, opt.draw) if _es_heroe(rep, opt.pies_asset) else None
        if pies:
            desfase = pies["desfase"]
            veredicto = "CUADRA" if desfase == 0 else f"DESFASE {desfase:+d} px"
            if desfase:
                veredicto += " (el dibujo se hunde bajo la planta)" if desfase > 0 else " (el dibujo flota sobre la planta)"
                mal_pies += 1
            print(
                f"  pies: ultimo pixel en ancla{pies['ultimo_px']:+d}, {opt.draw} {pies['draw']:+d}"
                f" -> dibujado en ancla{pies['dibujado']:+d}; {opt.pies} {pies['pies_define']:+d}  {veredicto}"
            )
        print()

    print(f"FRAMES: {len([r for r in reports if not r.get('tileset')])} asset(s), {clipped} pose(s) tocando borde lateral, {mal_pies} con los pies desalineados")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
