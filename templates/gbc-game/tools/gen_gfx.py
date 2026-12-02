#!/usr/bin/env python3
"""
Genera los PNG de origen del juego: tileset, nivel, heroe y orbes.

Todo es dibujo por codigo para que el arte sea reproducible y editable sin
herramientas externas. Requiere Pillow (incluido en el runtime del agente).

Uso:  python tools/gen_gfx.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
GFX = ROOT / "gfx"
GFX.mkdir(exist_ok=True)

# Indices 0-3. png2asset ordena los colores del PNG por luminancia y asigna el
# valor 0 al mas claro y 3 al mas oscuro, asi que el orden de esta lista tiene
# que ir de claro a oscuro para que indice y valor coincidan.
BG_COLORS = [(10, 14, 30), (70, 90, 160), (150, 190, 235), (240, 248, 255)]
# En sprites el valor 0 es transparente: el fondo tiene que ser el mas claro.
SPR_COLORS = [(255, 255, 255), (225, 250, 255), (90, 215, 235), (18, 70, 100)]

GLYPHS = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("010", "101", "111", "101", "101"),
    "B": ("110", "101", "110", "101", "110"),
    "C": ("011", "100", "100", "100", "011"),
    "E": ("111", "100", "111", "100", "111"),
    "G": ("011", "100", "101", "101", "011"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("110", "101", "101", "101", "101"),
    "O": ("010", "101", "101", "101", "010"),
    "P": ("110", "101", "110", "100", "100"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("011", "100", "010", "001", "110"),
    "T": ("111", "010", "010", "010", "010"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
}

# Orden EXACTO de los tiles en tileset.png (fila a fila, 8 columnas).
TILE_ORDER = [
    "floor", "floor_alt", "wall", "wall_top",
    "0", "1", "2", "3",
    "4", "5", "6", "7",
    "8", "9", "A", "B",
    "C", "E", "G", "H",
    "I", "M", "N", "O",
    "P", "R", "S", "T",
    "V", "W", "deco_dot", "deco_star",
]
GRID_COLS = 8


def make_image(w: int, h: int, colors) -> Image.Image:
    img = Image.new("P", (w, h))
    flat = [c for rgb in colors for c in rgb]
    flat += [0, 0, 0] * (256 - len(colors))
    img.putpalette(flat)
    return img


def draw_glyph(img: Image.Image, ox: int, oy: int, char: str, color: int = 3) -> None:
    rows = GLYPHS[char]
    px = img.load()
    for y, row in enumerate(rows):
        for x, bit in enumerate(row):
            if bit == "1":
                px[ox + 2 + x, oy + 2 + y] = color


def tile_image(kind: str) -> Image.Image:
    tile = make_image(8, 8, BG_COLORS)
    px = tile.load()
    for y in range(8):
        for x in range(8):
            px[x, y] = 0
    if kind == "floor":
        for y in range(8):
            for x in range(8):
                if (x * 3 + y * 5) % 11 == 0:
                    px[x, y] = 1
    elif kind == "floor_alt":
        for (x, y) in ((2, 2), (6, 6), (5, 2), (1, 6)):
            px[x, y] = 1
    elif kind == "wall":
        for y in range(8):
            for x in range(8):
                px[x, y] = 1 if (y % 4 in (0, 1)) else 2
                if y % 4 == 0:
                    px[x, y] = 3
                if y % 4 == 1 and (x + (0 if (y // 4) % 2 == 0 else 4)) % 8 in (3, 4):
                    px[x, y] = 0
    elif kind == "wall_top":
        for y in range(8):
            for x in range(8):
                px[x, y] = 2 if y < 2 else (1 if (x + y) % 3 else 0)
        for x in range(8):
            px[x, 0] = 3
            px[x, 1] = 3 if x % 2 == 0 else 2
    elif kind == "deco_dot":
        for y in range(8):
            for x in range(8):
                if 2 <= x <= 5 and 2 <= y <= 5:
                    px[x, y] = 2 if (x in (2, 5) or y in (2, 5)) else 1
    elif kind == "deco_star":
        stars = [(3, 1), (1, 3), (6, 3), (3, 6), (3, 3)]
        for (x, y) in stars:
            px[x, y] = 3
        for (x, y) in [(2, 3), (4, 3), (3, 2), (3, 4)]:
            px[x, y] = 2
    else:
        draw_glyph(tile, 0, 0, kind)
    return tile


def build_tileset() -> list[Image.Image]:
    return [tile_image(kind) for kind in TILE_ORDER]


def level_grid() -> list[list[str]]:
    """Mapa de 20x18 en nombres de tile; es la unica fuente de verdad del nivel."""
    w_t, h_t = 20, 18
    grid = []
    for ty in range(h_t):
        row = []
        for tx in range(w_t):
            if ty == 0:
                kind = "floor"
            elif ty == 1:
                kind = "floor_alt"
            elif ty == 2:
                kind = "wall_top"
            elif ty == h_t - 1 or tx == 0 or tx == w_t - 1:
                kind = "wall"
            else:
                kind = "floor" if (tx + ty) & 1 else "floor_alt"
                if tx % 6 == 3 and ty % 5 == 0:
                    kind = "deco_star"
            row.append(kind)
        grid.append(row)
    return grid


def build_level_from_grid(tiles: list[Image.Image], grid: list[list[str]]) -> Image.Image:
    idx = {kind: i for i, kind in enumerate(TILE_ORDER)}
    level = make_image(len(grid[0]) * 8, len(grid) * 8, BG_COLORS)
    for ty, row in enumerate(grid):
        for tx, kind in enumerate(row):
            level.paste(tiles[idx[kind]], (tx * 8, ty * 8))
    return level


def write_level_c(grid: list[list[str]]) -> None:
    """Emite src/gfx/level.c y level.h con los indices de tile del tileset.

    El mapa se genera aqui, no con png2asset -map: los indices del .c tienen que
    coincidir con tileset_tiles[], y -map -source_tileset numera el tileset de
    origen en orden de lectura del PNG (no en el orden en que -tiles_only emite
    los tiles), asi que sus indices no casan con las constantes T_*.
    """
    idx = {kind: i for i, kind in enumerate(TILE_ORDER)}
    values = [idx[kind] for row in grid for kind in row]
    w_t, h_t = len(grid[0]), len(grid)
    header = f"""// AUTOGENERADO por tools/gen_gfx.py -- no editar a mano
#ifndef LEVEL_H
#define LEVEL_H

#include <stdint.h>
#include <gbdk/platform.h>

#define level_WIDTH {w_t * 8}
#define level_HEIGHT {h_t * 8}
#define level_TILE_W 8
#define level_TILE_H 8
#define level_MAP_WIDTH {w_t}
#define level_MAP_HEIGHT {h_t}

BANKREF_EXTERN(level)
extern const unsigned char level_map[{w_t * h_t}];

#endif
"""
    body = f"""// AUTOGENERADO por tools/gen_gfx.py -- no editar a mano
#include <stdint.h>
#include <gbdk/platform.h>

BANKREF(level)

const unsigned char level_map[{w_t * h_t}] = {{
"""
    for y in range(h_t):
        line = values[y * w_t : (y + 1) * w_t]
        body += "\t" + ",".join(f"0x{v:02X}" for v in line) + ",\n"
    body += "};\n"
    (ROOT / "src" / "gfx" / "level.c").write_text(body, encoding="utf-8")
    (ROOT / "src" / "gfx" / "level.h").write_text(header, encoding="utf-8")



def build_hero() -> Image.Image:
    """2 frames de 16x16 lado a lado (32x16)."""
    img = make_image(32, 16, SPR_COLORS)
    px = img.load()
    for frame in range(2):
        ox = frame * 16
        bob = 1 if frame else 0
        for y in range(16):
            for x in range(16):
                px[ox + x, y] = 0
        # Cuerpo redondeado.
        for y in range(3 + bob, 15):
            for x in range(3, 13):
                dx, dy = abs(x - 8), abs(y - 9)
                if dx + dy <= 6:
                    px[ox + x, y] = 2
                elif dx + dy <= 7:
                    px[ox + x, y] = 3
        # Ojos.
        px[ox + 6, 7 + bob] = 3
        px[ox + 9, 7 + bob] = 3
        # Brillo inferior.
        px[ox + 7, 13] = 1
        px[ox + 8, 13] = 1
    return img


def build_orbs() -> Image.Image:
    """2 frames de 8x8 lado a lado (16x8)."""
    img = make_image(16, 8, SPR_COLORS)
    px = img.load()
    for frame in range(2):
        ox = frame * 8
        rx = 3 if frame == 0 else 2
        for y in range(8):
            for x in range(8):
                px[ox + x, y] = 0
                if abs(x - 3.5) + abs(y - 3.5) <= rx:
                    px[ox + x, y] = 2
                if abs(x - 3.5) + abs(y - 3.5) <= rx - 1:
                    px[ox + x, y] = 3
        px[ox + 3, 3] = 3
        px[ox + 4, 4] = 1
    return img


def emission_position(i: int) -> tuple[int, int]:
    """Posicion en la hoja para que png2asset emita el tile logico i en el indice i.

    png2asset no recorre el PNG en orden de lectura: agrupa en celdas de
    TILE_W x TILE_H = 8x16 px (el valor por defecto de -sw/-sh) y dentro de
    cada celda emite primero la mitad de arriba y luego la de abajo. Para que
    los indices de tileset_tiles[] coincidan con TILE_ORDER (y con las
    constantes T_* de game.h) dibujamos cada tile en la posicion que le toca.
    """
    band, rem = divmod(i, GRID_COLS * 2)
    return rem // 2, band * 2 + (rem % 2)


def main() -> None:
    tiles = build_tileset()
    rows = (len(tiles) + GRID_COLS - 1) // GRID_COLS
    rows += rows & 1  # la hoja se agrupa en celdas de 2 filas de tiles
    sheet = make_image(GRID_COLS * 8, rows * 8, BG_COLORS)
    for i, tile in enumerate(tiles):
        col, row = emission_position(i)
        sheet.paste(tile, (col * 8, row * 8))
    sheet.save(GFX / "tileset.png")

    grid = level_grid()
    build_level_from_grid(tiles, grid).save(GFX / "level.png")
    write_level_c(grid)
    build_hero().save(GFX / "hero.png")
    build_orbs().save(GFX / "orb.png")
    print(f"OK: {len(tiles)} tiles -> gfx/*.png + src/gfx/level.c")


if __name__ == "__main__":
    main()
