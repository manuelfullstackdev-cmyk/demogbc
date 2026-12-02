# 01 — Hardware de Game Boy Color que sí se nota en el juego

Solo entra aquí lo que cambia código de juego real. La fuente es GBDK-2020 4.5.0
(`include/gb/cgb.h`, `include/gb/hardware.h`) más el comportamiento comprobado en
el emulador incluido.

## 1. Detectar la consola y elegir modo

| Flag de `lcc` | Byte 0x143 | Resultado |
| --- | --- | --- |
| `-Wm-yC` | `0xC0` | Solo CGB: en DMG no arranca |
| `-Wm-yc` | `0x80` | CGB con mejoras, compatible DMG |
| (ninguno) | `0x00` | ROM de DMG |

En C, `_cpu` vale `CGB_TYPE` (`0x11`) en Color, `DMG_TYPE` (`0x01`) en DMG y
`MGB_TYPE` (`0xFF`) en Pocket. `DEVICE_SUPPORTS_COLOR` es el atajo:

```c
#include <gb/gb.h>
#include <gb/cgb.h>

if (DEVICE_SUPPORTS_COLOR) {
    set_bkg_palette(0, 1, bg_palette);   /* colores reales */
    cpu_fast();                          /* doble velocidad */
} else {
    BGP_REG = DMG_PALETTE(DMG_WHITE, DMG_LITE_GRAY, DMG_DARK_GRAY, DMG_BLACK);
}
```

## 2. Doble velocidad

`cpu_fast()` escribe `KEY1_REG` con `KEY1F_PREPARE|KEY1F_DBLSPEED` y ejecuta
`STOP`; `cpu_slow()` vuelve atrás. Detalles que importan:

- El **refresco de pantalla no se acelera**: VBlank sigue llegando ~59.7 veces por
  segundo. Con la CPU al doble tienes el doble de ciclos por frame, no el doble de
  frames. Para lógica a 60 Hz con CPU rápida:

```c
static uint8_t half;
while (1) {
    vsync();
    half ^= 1;
    if (half) continue;   /* la lógica avanza un tick cada dos VBlank */
    tick();
}
```

- `KEY1_REG` en modo doble tiene el bit 7 a 1; en modo normal a 0. Es la forma de
  comprobar que el cambio ocurrió de verdad.
- Al volver a `cpu_slow()` hay que esperar un VBlank antes de tocar VRAM, igual
  que siempre.

## 3. Paletas de color

Ocho paletas de fondo y ocho de sprite, 4 colores cada una (64 colores de fondo +
64 de sprite de los 32768 posibles). Formato: 5 bits por canal.

```c
const palette_color_t bg_palette[] = { RGB8(255,255,255), RGB8(180,180,190), RGB8(60,60,70), RGB8(0,0,0) };
set_bkg_palette(0, 1, bg_palette);          /* desde la paleta 0, una paleta */
set_bkg_palette_entry(2, 1, RGB8(0,0,0));   /* paleta 2, entrada 1 */
set_sprite_palette(0, 2, spr_palettes);     /* dos paletas de sprite de golpe */
```

Reglas que provocan bugs sutiles:

- `RGB8(r,g,b)` recorta a 5 bits: `RGB8(248,248,248)` y `RGB8(255,255,255)` dan el
  mismo color. Si necesitas el blanco exacto usa `RGB8(255,255,255)`.
- **El índice 0 es el color más claro y el 3 el más oscuro** en la escala que se
  dibuja habitualmente: el hardware no invierte nada, pero png2asset numera por
  luminancia (0 = más claro). Por eso `main.c` declara `bg_palettes` de claro a
  oscuro y coinciden índice con índice (ver `03-graficos.md`).
- En sprites, la **entrada 0 es transparente siempre**. Un sprite cuyo pixel usa el
  valor 0 muestra el fondo, así que el PNG del sprite necesita su color más claro
  como fondo.
- Cambiar una paleta en pleno frame puede hacer *tearing* en la parte alta: hazlo
  durante VBlank o al principio del frame.
- Los atributos por tile (qué paleta usa cada tile del mapa) viven en el **banco 1
  de VRAM**, no en el mapa. Ver `set_bkg_tiles` con `VBK_REG = VBK_ATTRIBUTES`.

## 4. VRAM: dos bancos y dónde va cada cosa

| Zona | Dirección | Contenido |
| --- | --- | --- |
| Tiles de fondo | `0x8000`-`0x97FF` | 256 tiles (o 128 desde `0x8800`) |
| Tiles de sprite | `0x8000`-`0x8FFF` | 256 tiles, **comparte** el inicio con los de fondo |
| Mapa de fondo | `0x9800`-`0x9BFF` | 32x32 |
| Mapa de ventana | `0x9C00`-`0x9FFF` | 32x32 |
| Banco 1 | mismas direcciones | segundo banco de tiles + atributos del mapa |

Consecuencias prácticas, todas verificadas en este proyecto:

1. `set_bkg_data(0, n, data)` escribe en **`0x9000`** si `LCDC` bit 4 = 0, y en
   `0x8000` si está a 1. `set_sprite_data(0, n, data)` escribe **siempre en
   `0x8000`**. Si mandas tiles de fondo con GDMA a `0x8000` mientras el bit 4 está
   a 0, la pantalla se queda negra y el código parece correcto.
2. Por eso el proyecto reparte: fondo en `0x9000` (índices 0-127), sprites en
   `0x8000` y **los índices de sprite empiezan después del último tile de fondo**,
   así un número de tile nunca significa dos cosas.
3. `VBK_REG = VBK_BANK_1` selecciona el segundo banco: sirve para tener 256 tiles
   extra y para leer/escribir atributos del mapa. Vuelve siempre a `VBK_BANK_0`.

## 5. WRAM: bancos y `SVBK_REG`

`0xC000`-`0xCFFF` es fijo; `0xD000`-`0xDFFF` tiene 7 bancos conmutables (banco 1 =
el de siempre). `SVBK_REG` selecciona el banco; escribir 0 equivale a 1.

```c
SVBK_REG = 2;                 /* 0xD000 pasa a ser el banco 2 */
*(uint8_t *)0xD000 = 42;
SVBK_REG = 1;                 /* vuelve al banco normal */
```

GBDK no cambia `SVBK_REG` por ti: si usas bancos, aísla el acceso en funciones
pequeñas y deja el banco restaurado al salir.

## 6. DMA: mover 1 KiB de golpe

`HDMA1..HDMA4` = origen (16 bits, sin el byte bajo) y destino en VRAM.
`HDMA5` = longitud/16 - 1, y el bit 7 elige modo:

| Modo | Bit 7 de `HDMA5` | Comportamiento |
| --- | --- | --- |
| General (GDMA) | `0` | Copia todo de golpe; **la CPU se detiene** hasta acabar |
| Por línea (HDMA) | `1` | Copia 16 B por HBlank; la CPU sigue viva |

```c
HDMA1_REG = (uint8_t)((uint16_t)src >> 8);
HDMA2_REG = (uint8_t)((uint16_t)src & 0xF0);
HDMA3_REG = (uint8_t)(((uint16_t)dst >> 8) & 0x1F);
HDMA4_REG = (uint8_t)((uint16_t)dst & 0xF0);
HDMA5_REG = (uint8_t)((len >> 4) - 1);     /* bit 7 = 0 -> GDMA */
```

**El error clásico**: `HDMA5F_BUSY` vale `0b10000000`, pero ese bit significa
"transferencia **no** activa". GBDK lo llama BUSY y el nombre engaña: tras un GDMA
`HDMA5` se lee `0xFF`, así que `while (HDMA5_REG & HDMA5F_BUSY);` **cuelga para
siempre** (así se quedó el primer ROM de este proyecto, con el PC atrapado en el
bucle). En GDMA no hay nada que esperar: la CPU ya se detuvo y sigue cuando el DMA
terminó.

**La segunda trampa**: los cuatro registros solo guardan la parte alta, así que el
DMA **ignora los 4 bits bajos** de origen y de destino y empieza en el múltiplo de
16 anterior. Si el array `hero_tiles[]` que genera png2asset cae en una dirección
terminada en `8`, la copia arranca 8 bytes antes y el sprite sale partido en
cuatro trozos. Antes de lanzar el DMA comprueba la alineación:

```c
if ((((uint16_t)src | dst | len) & 0x0Fu) == 0) {
    /* GDMA: rapido, pero solo con todo alineado a 16 bytes */
} else {
    memcpy((void *)dst, src, len);      /* solo con la LCD apagada */
}
```

## 7. Sprites: 40 en OAM, 10 por línea

- 40 entradas de 4 bytes en `0xFE00`. `LCDC` bit 2 elige 8x8 u 8x16.
- La PPU solo dibuja **10 por línea de barrido**; con más, parpadean o desaparecen
  según el orden de OAM (las primeras entradas tienen prioridad).
- **Coordenadas**: `move_sprite` y `move_metasprite_ex` reciben coordenadas OAM
  crudas, sin restar nada. Para dibujar en el píxel (x, y) de la pantalla hay que
  sumar: `x + 8`, `y + 16`. El proyecto lo encapsula en `SPR_X()`/`SPR_Y()`.
- El color de un sprite usa la paleta que diga su atributo (`OAMF_...`), y la
  entrada 0 es transparente.

## 8. Límites que rompen el arte

| Límite | Valor | Dónde se nota |
| --- | --- | --- |
| Colores por tile 8x8 | 4 | Un degradado suave se convierte en bandas |
| Colores por capa | 32 (8 paletas x 4) | El tile 33 usa una paleta que no existe |
| Tiles de fondo | 256 en bancos 0+1 | Se acaba el espacio antes que la ROM |
| Sprites en pantalla | 10 por línea | Un jefe grande parpadea |
| Tamaño de ROM por banco | 16 KiB | `romusage` avisa (ver `05-memoria.md`) |

`scripts/assets.py` comprueba los dos primeros antes de compilar y
`scripts/check_gfx.py` confirma que el `.c` generado sigue siendo fiel al PNG.

## 9. Arranque en consola real: logo y checksums

La boot ROM **no ejecuta tu código** hasta validar dos cosas:

| Qué | Dónde | Si falla |
| --- | --- | --- |
| Logo de Nintendo, 48 B | `0x0104`-`0x0133` | El logo baja en bucle y la consola no arranca |
| Checksum de cabecera | `0x014D` | Lo mismo: cuelgue en el logo |

El checksum se calcula sobre `0x0134`-`0x014C`:

```c
uint8_t x = 0;
for (uint16_t a = 0x0134; a <= 0x014C; a++) x = x - rom[a] - 1;
/* el resultado debe ser igual a rom[0x014D] */
```

El checksum global (`0x014E`) es la suma de todos los bytes de la ROM **excepto**
esos dos; también lo escribe `makebin`, pero la boot ROM no lo comprueba: sirve
para detectar ROMs corruptas o parcheadas.

No hay que escribir nada a mano. `lcc` llama a `makebin`, que inserta el logo y
calcula ambos checksums a partir de las opciones `-Wm-*`; por eso `project.json`
solo declara título, CGB y tipo de cartucho.

**Cuándo sí importa:** si parcheas la cabecera después de compilar (título, byte
CGB, tipo de cartucho), recalcula `0x014D` o vuelve a compilar. Un ROM con ese
checksum malo arranca en casi todos los emuladores y **se cuelga en hardware
real**: es el clásico "en el emulador va".

El byte CGB de `0x0143` decide el modo: `0x80` = compatible (colores en CGB,
grises en DMG), `0xC0` = solo CGB (en una DMG no arranca correctamente). Sin flag,
la consola arranca en modo DMG: ni paletas CGB ni doble velocidad. Este proyecto
usa `0x80` y tipo `0x1B` (MBC5 + RAM + batería).

`verify.py` comprueba logo y ambos checksums: `logo_nintendo`,
`checksum_header` y `checksum_global`.
