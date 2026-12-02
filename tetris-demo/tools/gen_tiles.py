#!/usr/bin/env python3
"""
Genera gfx/tileset.png: la hoja de 8x8 que usa todo el juego.

La hoja tiene EXACTAMENTE cuatro colores y cada valor de pixel es directamente
el valor de hardware (0-3), porque png2asset numera los colores del PNG por
luminancia (0 = mas claro). El color de cada pieza no esta en el PNG: se elige
en tiempo de ejecucion con la paleta CGB de la celda, asi que el mismo tile de
bloque sirve para las siete piezas.

Uso:  python tools/gen_tiles.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
GFX = ROOT / "gfx"
GFX.mkdir(exist_ok=True)

# 0 = fondo, 1 = luz, 2 = cuerpo, 3 = sombra/tinta. El orden de la lista es de
# claro a oscuro para que el indice del PNG y el valor de hardware coincidan.
COLORS = [
    (255, 255, 255),  # 0 fondo
    (170, 170, 170),  # 1 luz
    (85, 85, 85),     # 2 cuerpo
    (0, 0, 0),        # 3 sombra / tinta
]

# --- dibujos fijos de 8x8 ---------------------------------------------------

CELL = [
    "00000000", "00000000", "00000000", "00000000",
    "00000000", "00000000", "00000000", "00000001",
]

BLOCK = [
    "11111111",
    "12222223",
    "12222223",
    "12222223",
    "12222223",
    "12222223",
    "12222223",
    "33333333",
]

GHOST = [
    "00000000",
    "01111110",
    "01000010",
    "01000010",
    "01000010",
    "01000010",
    "01111110",
    "00000000",
]

FLASH = ["33333333"] * 8

SEP = [
    "30000000",
    "10000000",
    "30000000",
    "10000000",
    "30000000",
    "10000000",
    "30000000",
    "10000000",
]

PANEL = ["00000000"] * 8

# --- fuente 5x7 ------------------------------------------------------------

GLYPHS = {
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": ("..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".####"),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
}

# Orden EXACTO de los tiles: el indice de este array es el indice de tile que
# usan las constantes T_* de src/game.h.
TILE_ORDER = (
    ["cell", "block", "ghost", "flash", "sep", "panel"]
    + list("0123456789")
    + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    + ["blank"] * 6
)
GRID_COLS = 8

FIXED = {
    "cell": CELL,
    "block": BLOCK,
    "ghost": GHOST,
    "flash": FLASH,
    "sep": SEP,
    "panel": PANEL,
    "blank": PANEL,
}


def new_image(w: int, h: int) -> Image.Image:
    img = Image.new("P", (w, h), 0)
    flat = [c for rgb in COLORS for c in rgb]
    flat += [0, 0, 0] * (256 - len(COLORS))
    img.putpalette(flat)
    return img


def tile_image(kind: str) -> Image.Image:
    """Devuelve un tile de 8x8 con el glifo o el dibujo fijo pedido."""
    img = new_image(8, 8)
    px = img.load()
    if kind in FIXED:
        rows = FIXED[kind]
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                px[x, y] = int(ch)
        return img

    # Glifo 5x7 dentro de la celda de 8x8, con 1 px de margen izquierdo.
    rows = GLYPHS[kind]
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == "#":
                px[1 + x, y] = 3
    return img


def emission_position(i: int) -> tuple[int, int]:
    """Posicion en la hoja para que el tile logico i salga en el indice i.

    png2asset no recorre el PNG en orden de lectura: agrupa pixeles en celdas
    de 8x16 (el valor por defecto de -sw/-sh) y dentro de cada celda emite
    primero la mitad de arriba y despues la de abajo. Con GRID_COLS columnas,
    la celda 8x16 numero i ocupa media celda, asi que el tile i acaba en la
    columna rem//2 y en la fila band*2 + (rem%2).
    """
    band, rem = divmod(i, GRID_COLS * 2)
    return rem // 2, band * 2 + (rem % 2)


def main() -> None:
    tiles = [tile_image(kind) for kind in TILE_ORDER]
    if len(tiles) % (GRID_COLS * 2):
        raise SystemExit("la hoja se agrupa en celdas de 2 filas: hacen falta pares")

    rows = len(tiles) // GRID_COLS
    sheet = new_image(GRID_COLS * 8, rows * 8)
    for i, tile in enumerate(tiles):
        col, row = emission_position(i)
        sheet.paste(tile, (col * 8, row * 8))

    sheet.save(GFX / "tileset.png")

    index = {kind: i for i, kind in enumerate(TILE_ORDER)}
    print(f"OK: {len(tiles)} tiles ({rows} filas) -> gfx/tileset.png")
    print(f"    T_CELL={index['cell']} T_BLOCK={index['block']} T_GHOST={index['ghost']} "
          f"T_FLASH={index['flash']} T_SEP={index['sep']} T_PANEL={index['panel']}")
    print(f"    T_DIGIT_0={index['0']} T_A={index['A']}")


if __name__ == "__main__":
    main()
