#!/usr/bin/env python3
"""
Comprueba que el .c generado por png2asset coincide tile a tile con el PNG de
origen.

png2asset no recorre la imagen en orden de lectura: agrupa los pixeles en celdas
de TILE_W x TILE_H (los valores de -sw/-sh, 8x16 por defecto) y dentro de cada
celda emite primero la mitad de arriba y luego la de abajo. Ademas numera los
colores por luminancia: el indice 0 es el color mas claro y el 3 el mas oscuro.
Por eso el valor de cada pixel es 3 menos su posicion en la lista ordenada de
oscuro a claro.

Ese contrato no esta documentado y ya nos costo una tanda de glifos corruptos,
asi que aqui se recalcula desde el PNG y se compara con el .c. Si png2asset
cambia de criterio, este script falla antes de que el bug llegue al juego.

Uso:
    python scripts/check_gfx.py <proyecto>                 # todos los assets
    python scripts/check_gfx.py <proyecto> --asset tileset # solo uno
    python scripts/check_gfx.py <proyecto> --json
    python scripts/check_gfx.py <proyecto> --brief        # solo fallos + resumen
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import assets as gfx  # noqa: E402
import gbc_common as gbc  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Valida los .c de png2asset contra sus PNG.")
    p.add_argument("project", nargs="?", default=".", help="directorio del proyecto")
    p.add_argument("--asset", help="nombre base del asset (tileset, hero, ...)")
    p.add_argument("--json", action="store_true", help="salida JSON")
    p.add_argument("--brief", action="store_true", help="solo fallos y resumen")
    return p.parse_args(argv)


def luminance(rgb) -> float:
    r, g, b = rgb
    return 0.299 * r + 0.587 * g + 0.114 * b


def png_chunks(path: Path) -> dict:
    """Devuelve {'plte': bytes, 'idat': bytes} sin dependencias externas."""
    data = path.read_bytes()
    pos = 8
    out = {"plte": b"", "idat": b""}
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos : pos + 4], "big")
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        if ctype == b"PLTE":
            out["plte"] += chunk
        elif ctype == b"IDAT":
            out["idat"] += chunk
        elif ctype == b"IEND":
            break
        pos += 12 + length
    return out


def palette_rgb_table(chunks: dict) -> list:
    plte = chunks["plte"]
    return [tuple(plte[i : i + 3]) for i in range(0, len(plte), 3)]


def png_tiles(path: Path, sw: int, sh: int) -> tuple:
    """Devuelve (lista de tiles de 8x8 en orden de emision, tabla de paleta)."""
    info = gfx.png_info(path)
    if not (info["indexed"] and info["bit_depth"] == 8 and not info["interlaced"]):
        raise gbc.GBCError(f"{path.name}: hace falta un PNG indexado de 8 bits sin entrelazar")
    chunks = png_chunks(path)
    indices = gfx.decode_indexed(chunks["idat"], info["width"], info["height"])
    table = palette_rgb_table(chunks)

    used = sorted(set(indices))
    ranked = sorted(used, key=lambda i: (luminance(table[i]) if i < len(table) else i, i))
    value_of = {idx: 3 - rank for rank, idx in enumerate(ranked)}
    if len(ranked) > 4:
        raise gbc.GBCError(f"{path.name}: {len(ranked)} colores en uso; una paleta admite 4")

    w, h = info["width"], info["height"]
    tiles = []
    for cy in range(0, h - sh + 1, sh):
        for cx in range(0, w - sw + 1, sw):
            for by in range(sh // 8):
                for bx in range(sw // 8):
                    ox, oy = cx + bx * 8, cy + by * 8
                    px = []
                    for y in range(8):
                        row = (oy + y) * w
                        px.append([value_of.get(v, 0) for v in indices[row + ox : row + ox + 8]])
                    tiles.append(px)
    return tiles, table


def tile_bytes(px: list) -> list:
    out = []
    for y in range(8):
        lo = hi = 0
        for x in range(8):
            v = px[y][x] & 3
            lo |= (v & 1) << (7 - x)
            hi |= ((v >> 1) & 1) << (7 - x)
        out += [lo, hi]
    return out


def c_array(path: Path, name: str) -> list:
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(rf"\b{re.escape(name)}\s*\[[^\]]*\]\s*=\s*\{{", text)
    if not m:
        raise gbc.GBCError(f"{path}: no encuentro el array '{name}'")
    end = text.index("};", m.end())
    return [int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{2})", text[m.end() : end])]


def cell_size(entry: dict) -> tuple:
    """Tamano de celda que usa png2asset: -sw/-sh, 8x16 por defecto.

    Ojo: TILE_W/TILE_H del .h generado ya no son la celda sino el tile emitido
    (8x8 con -spr8x8), asi que el tamano de celda hay que sacarlo del manifiesto.
    """
    args = entry.get("args") or []
    sw = sh = None
    for i, a in enumerate(args):
        if a == "-sw" and i + 1 < len(args):
            sw = int(args[i + 1])
        elif a == "-sh" and i + 1 < len(args):
            sh = int(args[i + 1])
        elif a.startswith("-sw="):
            sw = int(a.split("=", 1)[1])
        elif a.startswith("-sh="):
            sh = int(a.split("=", 1)[1])
    return sw or 8, sh or 16


def c_constants(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    out = {}
    for key, val in re.findall(r"#define\s+(\w+)\s+(\d+)", text):
        out[key] = int(val)
    return out


def is_checkable(entry: dict) -> bool:
    """png2asset reordena los tiles en los modos -map/-bpp; aqui no se modelan."""
    args = entry.get("args") or []
    blocked = ("-map", "-use_map_attributes", "-use_map_palette", "-use_map_tileset", "-bpp", "-pack_mode")
    return not any(a in blocked or any(a.startswith(b + "=") for b in blocked) for a in args)


def uses_sprite_dedup(entry: dict) -> bool:
    """png2asset deduplica tiles (y sus espejos) salvo con -sprite_no_optimize.

    Con deduplicacion el .c no tiene los tiles del PNG en orden de lectura: los
    funde y elige el orden por hash, asi que la comparacion tile a tile no vale.
    """
    args = entry.get("args") or []
    return not any(str(a) == "-sprite_no_optimize" for a in args)


def check_dedup(project: Path, entry: dict, src: Path, out: Path, base: str, header: Path) -> dict:
    """Recompila el PNG en un temporal y compara los tiles con los del proyecto.

    Es la unica forma exacta de validar un asset deduplicado: reproduce el orden
    y los espejos que elige png2asset en vez de intentar adivinarlos.
    """
    import os
    import shutil

    result = {"asset": base, "src": str(src), "out": str(out), "ok": True, "problems": [], "notes": [], "tiles": 0}
    sdk = gbc.Sdk(gbc.find_gbdk(project))
    # Bajo build/: el borrado de un temporal del sistema puede estar vetado por
    # el sandbox de Windows y aqui el proyecto ya lo trata como descartable.
    base_tmp = project / "build" / ".check-gfx"
    tmp = base_tmp / f"{base}-{os.getpid()}"
    try:
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        fresh = tmp / out.name
        gfx.convert_png(sdk, project, dict(entry, src=str(src), out=str(fresh)), force=True)
        if not fresh.is_file():
            result["ok"] = False
            result["problems"].append(f"png2asset no genero {out.name} al reconvertir {src.name}")
            return result
        want = c_array(fresh, f"{base}_tiles")
        got = c_array(out, f"{base}_tiles")
        result["tiles"] = len(want) // 16
        if len(got) != len(want):
            result["ok"] = False
            result["problems"].append(
                f"{out.name}: {len(got)} bytes de tiles y el PNG reconvertido da {len(want)}; "
                f"el .c esta viejo, ejecuta scripts/assets.py --force"
            )
            return result
        if got != want:
            idx = next(i for i in range(len(got)) if got[i] != want[i])
            result["ok"] = False
            result["problems"].append(
                f"{out.name}: tile {idx // 16} byte {idx % 16} distinto del PNG; "
                f"el .c esta viejo, ejecuta scripts/assets.py --force"
            )
            return result
        if header.is_file():
            fresh_header = fresh.with_suffix(".h")
            if fresh_header.is_file():
                key = f"{base}_TILE_COUNT"
                old = c_constants(header).get(key)
                new = c_constants(fresh_header).get(key)
                if old is not None and new is not None and old != new:
                    result["ok"] = False
                    result["problems"].append(f"{header.name}: {key} {old} y el PNG reconvertido da {new}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return result


def check_asset(project: Path, entry: dict) -> dict:
    src = project / entry["src"]
    out = project / entry["out"]
    base = out.stem
    header = out.with_suffix(".h")
    result = {"asset": base, "src": str(src), "out": str(out), "ok": True, "problems": [], "notes": [], "tiles": 0}

    if not out.is_file():
        result["ok"] = False
        result["problems"].append(f"falta {out.name}; ejecuta scripts/assets.py")
        return result

    consts = c_constants(header) if header.is_file() else {}
    sw, sh = cell_size(entry)
    result["cell"] = [sw, sh]
    if header.is_file() and (consts.get(f"{base}_TILE_W"), consts.get(f"{base}_TILE_H")) != (sw, sh):
        result["notes"].append(
            f"{header.name} declara tiles de {consts.get(f'{base}_TILE_W')}x{consts.get(f'{base}_TILE_H')}; "
            f"la celda de conversion es {sw}x{sh} (normal con -spr8x8/-spr8x16)"
        )

    if uses_sprite_dedup(entry):
        try:
            return check_dedup(project, entry, src, out, base, header)
        except (gbc.GBCError, OSError, ValueError) as exc:
            result["ok"] = False
            result["problems"].append(str(exc))
            return result

    tiles, _ = png_tiles(src, sw, sh)
    expected = c_array(out, f"{base}_tiles")
    result["tiles"] = len(tiles)

    if len(expected) != len(tiles) * 16:
        result["ok"] = False
        result["problems"].append(
            f"{out.name}: {len(expected)} bytes y el PNG da {len(tiles) * 16} ({len(tiles)} tiles de 8x8)"
        )
        return result

    for i, px in enumerate(tiles):
        got = expected[i * 16 : (i + 1) * 16]
        want = tile_bytes(px)
        if got != want:
            diff = next(j for j in range(16) if got[j] != want[j])
            result["ok"] = False
            result["problems"].append(
                f"tile {i} byte {diff}: esperado 0x{want[diff]:02X}, en el .c 0x{got[diff]:02X}"
            )
            break
    return result


def main(argv=None) -> int:
    args = parse_args(argv)
    project = Path(args.project).resolve()
    try:
        manifest = gfx.load_manifest(project)
    except (gbc.GBCError, OSError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc), "results": [], "skipped": []}, indent=2, ensure_ascii=False))
        elif args.brief:
            print(f"[FALLA] {exc}")
        else:
            gbc.warn(f"[FALLA] {exc}")
        return 1
    entries = manifest.get("png2asset") or []
    if args.asset:
        entries = [e for e in entries if Path(e["out"]).stem == args.asset]
        if not entries:
            gbc.fail(f"no hay ningun asset '{args.asset}' en assets.json")

    results = []
    skipped = []
    for entry in entries:
        base = Path(entry.get("out", "?")).stem
        if not is_checkable(entry):
            skipped.append(base)
            continue
        try:
            results.append(check_asset(project, entry))
        except (gbc.GBCError, KeyError, ValueError) as exc:
            results.append({"asset": base, "ok": False, "problems": [str(exc)], "notes": [], "tiles": 0})

    if args.json:
        print(json.dumps({"results": results, "skipped": skipped}, indent=2, ensure_ascii=False))
    elif args.brief:
        if not results and not skipped:
            print("[aviso] assets.json no declara ningun png2asset")
        else:
            bad = [r for r in results if not r["ok"]]
            for r in bad:
                print(f"[FALLA] {r['asset']}")
                for p in r["problems"]:
                    print(f"        {p}")
            if not bad:
                total = sum(r["tiles"] for r in results)
                print(f"[OK] {len(results)} assets, {total} tiles coinciden con el PNG")
            if skipped:
                print(f"[nota] sin comparar (modo -map/-bpp): {', '.join(skipped)}")
    else:
        for r in results:
            if r["ok"]:
                gbc.info(f"[OK  ] {r['asset']}: {r['tiles']} tiles coinciden con el PNG")
                for n in r.get("notes") or []:
                    print(f"        nota: {n}")
            else:
                gbc.warn(f"[FALLA] {r['asset']}")
                for p in r["problems"]:
                    print(f"        {p}")
        if skipped:
            print(f"[nota] sin comparar (modo -map/-bpp): {', '.join(skipped)}")
        if not results and not skipped:
            print("[aviso] assets.json no declara ningun png2asset")

    bad = [r for r in results if not r["ok"]]
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
