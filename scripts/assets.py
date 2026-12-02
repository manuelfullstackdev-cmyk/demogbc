#!/usr/bin/env python3
"""
Pipeline de assets para GBC: convierte PNGs con png2asset y comprime datos con
gbcompress, siguiendo el manifiesto assets.json del proyecto.

Uso:
    python scripts/assets.py                # convierte todo lo declarado
    python scripts/assets.py --check        # solo valida PNGs (dimensiones/paleta)
    python scripts/assets.py --json

Formato de assets.json:
{
  "png2asset": [
    {"src": "gfx/hero.png",   "out": "assets/hero.c",   "args": ["-sw", "8", "-sh", "8", "-spr8x16"]},
    {"src": "gfx/tiles.png",  "out": "assets/tiles.c",  "args": ["-map", "-use_map_attributes"], "bank": 3}
  ],
  "gbcompress": [
    {"src": "assets/map.bin", "out": "assets/map.c", "varname": "map_data", "alg": "zx0", "bank": 3}
  ]
}
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gbc_common as gbc  # noqa: E402

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Convierte y comprime assets para GBC.")
    p.add_argument("project", nargs="?", default=".", help="directorio del proyecto")
    p.add_argument("--gbdk", help="raiz de GBDK")
    p.add_argument("--check", action="store_true", help="solo validar, sin convertir")
    p.add_argument("--force", action="store_true", help="reconvertir aunque el .c sea mas nuevo")
    p.add_argument("--json", action="store_true", help="salida JSON")
    return p.parse_args(argv)


def png_info(path: Path) -> dict:
    """Lee IHDR, PLTE e IDAT sin dependencias externas."""
    data = path.read_bytes()
    if not data.startswith(PNG_SIG):
        raise gbc.GBCError(f"{path} no es un PNG")
    pos = 8
    info = {
        "width": 0,
        "height": 0,
        "bit_depth": 0,
        "color_type": 0,
        "interlaced": False,
        "colors": 0,
        "indexed": False,
        "used": None,
        "max_tile_colors": None,
    }
    idat = bytearray()
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        if ctype == b"IHDR":
            w, h, depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk[:13])
            info.update(width=w, height=h, bit_depth=depth, color_type=color_type)
            info["indexed"] = color_type == 3
            info["interlaced"] = interlace != 0
        elif ctype == b"PLTE":
            info["colors"] = length // 3
        elif ctype == b"IDAT":
            idat += chunk
        elif ctype == b"IEND":
            break
        pos += 12 + length
    if info["indexed"] and info["bit_depth"] == 8 and not info["interlaced"]:
        indices = decode_indexed(idat, info["width"], info["height"])
        info["used"] = len(set(indices))
        info["max_tile_colors"] = max_tile_colors(indices, info["width"], info["height"])
    return info


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def decode_indexed(idat: bytes, width: int, height: int) -> bytes:
    """Descomprime y des-filtra un PNG indexado de 8 bits (interlace 0)."""
    raw = zlib.decompress(bytes(idat))
    prev = bytearray(width)
    out = bytearray()
    pos = 0
    for _ in range(height):
        filt = raw[pos]
        pos += 1
        line = bytearray(raw[pos : pos + width])
        pos += width
        if filt == 1:
            for x in range(1, width):
                line[x] = (line[x] + line[x - 1]) & 0xFF
        elif filt == 2:
            for x in range(width):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif filt == 3:
            for x in range(width):
                left = line[x - 1] if x else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif filt == 4:
            for x in range(width):
                left = line[x - 1] if x else 0
                corner = prev[x - 1] if x else 0
                line[x] = (line[x] + _paeth(left, prev[x], corner)) & 0xFF
        elif filt != 0:
            raise gbc.GBCError(f"filtro PNG desconocido: {filt}")
        out += line
        prev = line
    return bytes(out)


def max_tile_colors(indices: bytes, width: int, height: int) -> int:
    """Maximo de colores distintos en un bloque de 8x8 (limite real del hardware)."""
    best = 0
    for ty in range(0, height, 8):
        for tx in range(0, width, 8):
            seen = set()
            for y in range(ty, min(ty + 8, height)):
                row = y * width
                seen.update(indices[row + tx : row + min(tx + 8, width)])
            best = max(best, len(seen))
    return best


def check_png(path: Path, info: dict, problems: list, notes: list) -> None:
    w, h = info["width"], info["height"]
    if w % 8 or h % 8:
        problems.append(f"{path.name}: {w}x{h} no es multiplo de 8; png2asset recortara o fallara.")
    if not info["indexed"]:
        notes.append(f"{path.name}: PNG no indexado; png2asset cuantizara (puede alterar colores).")
    colors = info["used"] or info["colors"] or (1 << info["bit_depth"] if info["indexed"] else 0)
    if colors > 32:
        problems.append(
            f"{path.name}: {colors} colores; el hardware GBC admite 4 por paleta y 8 paletas BG + 8 OBJ (32 unicos por capa)."
        )
    elif colors > 4:
        notes.append(
            f"{path.name}: {colors} colores -> requiere {-(-colors // 4)} paletas CGB; revisa que los tiles de una misma paleta compartan los 4 colores."
        )
    peak = info["max_tile_colors"]
    if peak is not None and peak > 4:
        problems.append(
            f"{path.name}: un tile de 8x8 usa {peak} colores; como maximo puede usar 4 (una paleta)."
        )


def stat_label(key: str) -> str:
    """'hero_TILE_COUNT' -> 'hero tiles'."""
    for suffix, label in (("_TILE_COUNT", "tiles"), ("_PALETTE_COUNT", "paletas")):
        if key.endswith(suffix):
            return f"{key[: -len(suffix)]} {label}"
    return key


def load_manifest(project_dir: Path) -> dict:
    path = project_dir / "assets.json"
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise gbc.GBCError(f"assets.json invalido: {exc}") from exc
    if not isinstance(data, dict):
        raise gbc.GBCError("assets.json debe ser un objeto JSON")
    return data


def convert_png(sdk: gbc.Sdk, project_dir: Path, entry: dict, force: bool) -> dict:
    src = (project_dir / entry["src"]).resolve()
    if not src.is_file():
        raise gbc.GBCError(f"Falta el PNG {src}")
    out = (project_dir / entry.get("out", src.with_suffix(".c").relative_to(project_dir))).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    if not force and out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
        return {"src": str(src), "out": str(out), "skipped": True}

    cmd = [sdk.tool("png2asset"), src, *[str(a) for a in entry.get("args", [])], "-o", out]
    if entry.get("bank") is not None:
        cmd += ["-b", str(entry["bank"])]
    res = gbc.run(cmd, cwd=project_dir)
    if not res.ok:
        raise gbc.GBCError(f"png2asset fallo para {src.name}:\n{res.tail(20)}")

    header = out.with_suffix(".h")
    stats = {}
    if header.is_file():
        for line in header.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.startswith("#define"):
                continue
            parts = line.split()
            if len(parts) >= 3 and (parts[1].endswith("_TILE_COUNT") or parts[1].endswith("_PALETTE_COUNT")):
                stats[parts[1]] = parts[2]
    return {"src": str(src), "out": str(out), "stats": stats, "skipped": False}


def compress(sdk: gbc.Sdk, project_dir: Path, entry: dict) -> dict:
    src = (project_dir / entry["src"]).resolve()
    if not src.is_file():
        raise gbc.GBCError(f"Falta el binario {src}")
    out = (project_dir / entry["out"]).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        sdk.tool("gbcompress"),
        *(["--alg=" + str(entry["alg"])] if entry.get("alg") else []),
        *(["--varname=" + str(entry["varname"])] if entry.get("varname") else []),
        *(["--bank=" + str(entry["bank"])] if entry.get("bank") is not None else []),
        "--cout",
        src,
        out,
    ]
    res = gbc.run(cmd, cwd=project_dir)
    if not res.ok:
        raise gbc.GBCError(f"gbcompress fallo para {src.name}:\n{res.tail(20)}")
    ratio = out.stat().st_size / max(1, src.stat().st_size)
    return {
        "src": str(src),
        "out": str(out),
        "input_bytes": src.stat().st_size,
        "output_c_bytes": out.stat().st_size,
        "ratio": round(ratio, 3),
        "alg": entry.get("alg", "gb"),
    }


def main(argv=None) -> int:
    args = parse_args(argv)
    project_dir = Path(args.project).resolve()
    cfg = gbc.load_project(project_dir)
    manifest = load_manifest(project_dir)
    sdk = gbc.Sdk(Path(args.gbdk).resolve()) if args.gbdk else gbc.Sdk(gbc.find_gbdk(project_dir))

    pngs = manifest.get("png2asset", [])
    report = {"png2asset": [], "gbcompress": [], "problems": [], "notes": []}

    for entry in pngs:
        src = (project_dir / entry["src"]).resolve()
        if not src.is_file():
            report["problems"].append(f"Falta {entry['src']}")
            continue
        info = png_info(src)
        check_png(src, info, report["problems"], report["notes"])
        if not args.check:
            report["png2asset"].append(convert_png(sdk, project_dir, entry, args.force))
            report["png2asset"][-1]["png"] = info

    if not args.check:
        for entry in manifest.get("gbcompress", []):
            report["gbcompress"].append(compress(sdk, project_dir, entry))

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 1 if report["problems"] else 0

    for item in report["png2asset"]:
        state = "sin cambios" if item["skipped"] else "convertido"
        stats = ", ".join(f"{stat_label(k)}={v}" for k, v in item.get("stats", {}).items())
        png = item.get("png") or {}
        if png.get("used"):
            extra = f"{png['used']} colores, max {png['max_tile_colors']}/tile"
            stats = f"{stats}; {extra}" if stats else extra
        print(f"[png2asset] {Path(item['src']).name} -> {Path(item['out']).name} ({state}{': ' + stats if stats else ''})")

    for item in report["gbcompress"]:
        print(
            f"[gbcompress] {Path(item['src']).name}: {item['input_bytes']} B -> .c {item['output_c_bytes']} B "
            f"(alg={item['alg']}, ratio {item['ratio']})"
        )

    for note in report["notes"]:
        print(f"[nota] {note}")
    for problem in report["problems"]:
        print(f"[error] {problem}", file=sys.stderr)

    if not pngs and not manifest.get("gbcompress"):
        print("[aviso] No hay assets.json con entradas; nada que convertir.")

    return 1 if report["problems"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
