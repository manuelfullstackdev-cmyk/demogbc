# 03 — Gráficos: png2asset, metasprites y el orden real de los tiles

Este capítulo es el que más tiempo ahorra, porque casi todos los bugs visuales del
proyecto salieron de aquí.

## 1. Del PNG al `.c`

`assets.json` declara cada conversión; `scripts/assets.py` la ejecuta.

```json
{
  "png2asset": [
    {
      "src": "gfx/tileset.png",
      "out": "src/gfx/tileset.c",
      "args": ["-tiles_only"]
    },
    {
      "src": "gfx/hero.png",
      "out": "src/gfx/hero.c",
      "args": ["-sw", "16", "-sh", "16", "-spr8x8"]
    }
  ],
  "gbcompress": []
}
```

```bash
python scripts/assets.py .            # convierte lo que cambio (mtime)
python scripts/assets.py . --force    # convierte todo
python scripts/assets.py . --check    # solo valida los PNG, no escribe
```

Flags que usa el proyecto y qué hacen:

| Flag | Efecto |
| --- | --- |
| `-tiles_only` | Emite un array de tiles y sus `_TILE_COUNT`; sin mapa ni metasprites |
| `-sw N -sh M` | Tamaño de **celda** (un sprite o un bloque), por defecto 8x16 |
| `-spr8x8` | Parte el sprite en sprites de 8x8 (`_TILE_W/_TILE_H` pasan a 8) |
| `-spr8x16` | Fuerza sprites de 8x16 en el modo hardware |
| `-keep_duplicate_tiles` | Conserva los tiles repetidos y sus índices (tilesets con `T_*` fijos) |
| `-sprite_no_optimize` | No compacta ni reordena los frames de un sprite indexado a mano |
| `-b N` | Banco de ROM del array generado |
| `-map` | Genera además mapa + metatiles (**reordena** los tiles; ver «Índices fijos» en §2) |

**No uses `-sw 8 -sh 8` con `-tiles_only`.** Comprobado en el proyecto TETRIS: con
la celda por defecto (8x16) una hoja de 64x48 da 48 tiles; con `-sw 8 -sh 8` da
**96** (duplica) y encima el índice deja de corresponder al orden de lectura.
Dibuja la hoja con `emission_position()` (celda 8x16) y deja que cada celda emita
sus dos mitades.

## 2. El orden de emisión de `png2asset` (comprobado a mano)

`png2asset` **no** recorre el PNG en orden de lectura. Para cada celda de
`sw` x `sh` píxeles emite bloques de 8x8 en orden de fila, y las celdas avanzan de
izquierda a derecha y de arriba abajo:

```
para cada celda (cy, cx):
    para by en 0 .. sh/8-1:
        para bx en 0 .. sw/8-1:
            emitir tile de 8x8 en (cx*sw + bx*8, cy*sh + by*8)
```

Con el valor por defecto `8x16` una hoja de 64x32 (8x4 tiles de 8x8) se lee como
4 celdas de 8x16 por fila: primero la mitad superior de las cuatro, luego la
inferior, y después la fila de celdas siguiente. Resultado: si dibujas los tiles en
orden de lectura, `tileset_tiles[3]` **no** es el cuarto tile que dibujaste.

Solución que usa este proyecto: dibujar cada tile en la posición que `png2asset`
le va a asignar (`emission_position()` en `tools/gen_gfx.py`), de modo que el
índice del array coincida con el índice lógico y con las constantes `T_*`:

```python
def emission_position(i):
    band, rem = divmod(i, GRID_COLS * 2)   # GRID_COLS = 8 celdas por fila
    return rem // 2, band * 2 + (rem % 2)  # (columna, fila) de tiles de 8x8
```

La alternativa (usar `-map -source_tileset`) **no** funciona aquí: `-map` numera
los tiles del tileset de origen en orden de lectura del PNG, que no coincide con el
orden en que `-tiles_only` emite, así que los índices del mapa no casan con los del
array. Por eso `src/gfx/level.c` se genera desde Python con los índices ya correctos
(`write_level_c()`) y no con `-map`.

**Verificación automática**: `scripts/check_gfx.py` decodifica el PNG, reconstruye
los tiles con la misma regla de celdas y compara byte a byte con el `.c`:

```
[OK  ] tileset: 32 tiles coinciden con el PNG
[OK  ] hero: 8 tiles coinciden con el PNG
[OK  ] orb: 2 tiles coinciden con el PNG
```

Si alguien regenera el arte y se olvida de convertir (o al revés), esta comprobación
falla y `verify.py` lo marca como error. Omite a propósito los assets con `-map` o
`-bpp`, donde el orden es otro y comparar daría falsos positivos.

### Índices fijos: la deduplicación rompe el contrato

`png2asset` **elimina tiles duplicados por defecto**. Eso está bien si el código solo
usa los metasprites generados, pero rompe cualquier array indexado a mano:

- En un tileset con `-tiles_only`, `_TILE_COUNT` baja y los `T_*` posteriores al
  primer duplicado se desplazan. En OFRENDA SNAKE, 112 tiles se convirtieron en 102 y
  los glifos salieron cambiados.
- En un sprite con frames fijos (`head_metasprites[0..3]`), la deduplicación puede
  reordenar los tiles. El PNG de 64x16 daba 16 tiles de 8x8 (256 B) y el `.c` salió
  con 10 (160 B).

Solución:

```json
{ "src": "gfx/tileset.png", "out": "src/gfx/tileset.c",
  "args": ["-tiles_only", "-keep_duplicate_tiles"] }
{ "src": "gfx/head.png", "out": "src/gfx/head.c",
  "args": ["-sw", "16", "-sh", "16", "-spr8x8", "-sprite_no_optimize"] }
```

No hace falta desactivar la deduplicación si el sprite se dibuja solo con
`xxx_metasprites[]`: en ese caso png2asset reescribe los índices y el resultado es
correcto. La regla es: **si el código C menciona un índice de tile, desactívala**.

Después de cambiar `assets.json`: `assets.py` → `check_gfx.py` → `verify.py`. Si
`check_gfx` dice que el `.c` tiene menos bytes o menos tiles que el PNG, este es el
primer sitio donde mirar.

## 3. Paleta: el indice del PNG sigue la luminancia (0 = mas claro)

`png2asset` **no** respeta el orden de la paleta del PNG: ordena los colores unicos
por luminancia y asigna el valor de hardware de mas claro a mas oscuro:

```
0 = color mas claro del PNG
1 = siguiente
2 = siguiente
3 = color mas oscuro
```

Comprobado con cuatro PNG sinteticos de un solo color y con el arte de la plantilla
(comparando `hero.c` con `hero.png` pixel a pixel):

| Color PNG | Valor en el tile |
| --- | --- |
| `(255,255,255)` | 0 |
| `(225,250,255)` | 1 |
| `(90,215,235)` | 2 |
| `(18,70,100)` | 3 |
| grises 250 / 240 / 230 / 220 | 0 / 1 / 2 / 3 |

No es un umbral fijo de luminancia sino un ranking: con cuatro grises casi
identicos el reparto es 0, 1, 2, 3. Da igual que el PNG sea indexado o RGB.

Consecuencia practica: **declara las paletas de claro a oscuro**, en el mismo orden
en que `png2asset` numera el arte. Asi la entrada *i* de la paleta CGB coincide con
el valor *i* del tile y no hay que girar nada mentalmente:

```c
/* main.c: entrada 0 = color mas claro, entrada 3 = mas oscuro */
const palette_color_t bg_palettes[16] = {
    RGB8(150,206,255), RGB8(62,104,180), RGB8(26,36,74), RGB8(10,14,30),
    ...
};
```

Si se invierte, el sintoma es inconfundible: el campo se ve **negro** con las
paredes brillantes, y todo el arte con los colores cambiados de sitio. Asi se
encontro y arreglo este bug en `main.c`.

### Sprites: el valor 0 es transparente

En una paleta de objetos la entrada 0 no se pinta: es el "sin dibujar". Como el
valor 0 va al color **mas claro** del PNG, el fondo de un PNG de sprite tiene que
ser su color mas claro, no magenta ni negro. Es lo que hace la plantilla:

```python
# tools/gen_gfx.py
SPR_COLORS = [(255, 255, 255),  # 0: fondo = transparente (el mas claro)
              (225, 250, 255),  # 1: brillo
              (90, 215, 235),   # 2: cuerpo
              (18, 70, 100)]    # 3: contorno
```

y la paleta de objetos se declara en el mismo orden:

```c
/* 0 transparente, 1 brillo, 2 cuerpo, 3 contorno/nucleo */
static const palette_color_t spr_palettes[8] = {
    RGB8(0, 0, 0),   RGB8(225, 250, 255), RGB8(90, 215, 235),  RGB8(18, 70, 100),
    RGB8(0, 0, 0),   RGB8(255, 240, 180), RGB8(240, 140, 20),  RGB8(120, 50, 0),
};
```

Error tipico: poner magenta `(255,0,255)` como fondo del sprite "porque es el color
transparente clasico". Su luminancia es media, asi que cae en el valor 2 y el sprite
sale con un **rectangulo opaco** de ese color alrededor. Paso exactamente en la
plantilla y se detecto con una captura del emulador, no compilando.


## 4. Límites de color que hay que respetar al dibujar

| Regla | Consecuencia si se rompe |
| --- | --- |
| Máx. 4 colores por tile de 8x8 | png2asset reparte el tile entre paletas y el resultado se ve mal |
| Máx. 32 colores por capa (8 paletas x 4) | Los tiles sobrantes usan una paleta inexistente |
| Sprites: 1 color transparente | El contorno aparece negro o desaparece |
| Fondo y sprites en VRAM compartida | Un índice de tile puede significar dos cosas |

`assets.py` mide los dos primeros leyendo el IHDR/PLTE/IDAT del PNG (sin Pillow) y
los reporta antes de compilar: `[OK] 4 colores, max 4/tile`.

### Cuerpos largos: tiles de fondo, no sprites

La PPU no puede mostrar más de **10 sprites en una misma línea de barrido** (y 40 en
total). Un cuerpo de serpiente de 12 celdas son 12 sprites de 8x8 que, al estar en la
misma fila, se pierden a partir del décimo. El patrón que funciona es dibujar el
cuerpo como tiles de fondo (`set_bkg_tiles` + `set_bkg_attribute_xy`) y reservar OAM
para la cabeza, los objetos y el portal. Así el cuerpo puede crecer sin tocar el
límite de sprites, a cambio de llevar su rastro en una matriz de celdas.

## 5. Metasprites y coordenadas (la trampa de los 8/16 píxeles)

`png2asset` genera los metasprites con el **pivote centrado**:

```c
const metasprite_t hero_metasprite0[] = {
    METASPR_ITEM(-8, -8, 0, S_PAL(0)),   /* 16x16 -> cuatro sprites 8x8 */
    METASPR_ITEM( 0,  8, 1, S_PAL(0)),
    METASPR_ITEM( 8, -8, 2, S_PAL(0)),
    METASPR_ITEM( 0,  8, 3, S_PAL(0)),
    METASPR_TERM
};
const metasprite_t orb_metasprite0[] = {
    METASPR_ITEM(-4, -4, 0, S_PAL(0)),   /* 8x8 -> desplazamiento -4,-4 */
    METASPR_TERM
};
```

Y aquí está el detalle que cuesta una tarde: **GBDK no añade el sesgo de 8/16
píxeles**. `move_sprite()` y `move_metasprite_ex()` escriben las coordenadas tal
cual en OAM, y OAM tiene su origen 8 px a la izquierda y 16 px arriba del área
visible. Para dibujar en el píxel (x, y) de la pantalla:

```c
#define SPR_X(x) ((x) + 8)     /* game.h */
#define SPR_Y(y) ((y) + 16)

move_metasprite_ex(hero_metasprites[frame], HERO_TILE_BASE, 0, 0, SPR_X(px), SPR_Y(py));
```

Sin ese `+8/+16` los sprites salen desplazados arriba-izquierda (en este proyecto se
vieron exactamente 16 y 24 px fuera de sitio antes de corregirlo).

Firma: `move_metasprite_ex(const metasprite_t *spr, uint8_t base_tile,
uint8_t base_prop, uint8_t base_sprite, uint8_t x, uint8_t y)`. `move_metasprite`
está obsoleta; usa `..._ex`.

## 6. Flujo de arte recomendado

1. Dibuja en un editor indexado con **4 colores por tile** y guarda PNG de 8 bits.
2. Si el arte es procedural (como `templates/gbc-game`), genera los PNG con
   `tools/gen_gfx.py` y vuelca también el mapa a `.c`.
3. `python scripts/assets.py .` para convertir.
4. `python tools/check_gfx.py` (o `scripts/check_gfx.py .`) para confirmar que el
   `.c` es fiel al PNG.
5. `python scripts/build.py .` y mira el ROM en el emulador.

Pillow solo hace falta para el paso 2. En esta máquina el Python del sistema no lo
tiene; usa el Python incluido con el runtime de DSH (`load_workspace_dependencies`
da la ruta) o instala Pillow en un entorno propio.
