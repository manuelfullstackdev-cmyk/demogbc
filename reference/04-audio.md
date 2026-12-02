# 04 — Audio: la APU por registros y efectos sin motor

GBDK no trae motor de música. La APU de la Game Boy son cuatro canales y ocho
registros por canal, así que para efectos cortos lo más barato (y lo más pequeño en
ROM) es escribir los registros a mano, como hace `src/sfx.c`.

## 1. Canales y registros

| Canal | Tipo | Registros | Uso típico |
| --- | --- | --- | --- |
| 1 | Pulso con barrido | `NR10`-`NR14` | Melodía, efectos agudos |
| 2 | Pulso | `NR21`-`NR24` | Armonía, segundo efecto |
| 3 | Onda (32 muestras) | `NR30`-`NR34` | Bajos, voces muestreadas |
| 4 | Ruido | `NR41`-`NR44` | Explosiones, golpes, game over |
| Global | Mezcla y encendido | `NR50`, `NR51`, `NR52` | Volumen y panorámica |

Enciende siempre la APU antes de tocar nada:

```c
NR52_REG = 0x80;   /* APU encendida */
NR50_REG = 0x77;   /* volumen maestro izquierda/derecha */
NR51_REG = 0xFF;   /* los cuatro canales en ambos lados */
```

`NR52` bit 7 es el interruptor general: si está a 0, el resto de registros se leen
como 0 y no suena nada. En DMG, apagarla borra los registros.

## 2. Un tono de pulso en cuatro escrituras

```c
static void tone(uint16_t x, uint8_t volume, uint8_t decay) {
    NR11_REG = 0x80;                                  /* duty 50% */
    NR12_REG = (uint8_t)((volume << 4) | (decay & 0x07)); /* volumen + envolvente */
    NR13_REG = (uint8_t)(x & 0xFFu);                  /* frecuencia, byte bajo */
    NR14_REG = (uint8_t)(0x80u | ((x >> 8) & 0x07u)); /* trigger + byte alto */
}
```

- La frecuencia son 11 bits y la relación es `f = 131072 / (2048 - x)`. Valores
  útiles: `1750` ≈ 440 Hz, `1923` ≈ 1 kHz, `2000` ≈ 2 kHz. Si `x` se pasa de 2047
  el canal se queda mudo.
- `NR12` = `(volumen << 4) | direccion y ritmo de envolvente`. `0xF3` es "volumen
  15, bajar rápido"; `0x00` silencia el canal.
- Escribir `NR14` con el bit 7 a 1 **dispara** la nota; sin ese bit no suena aunque
  todo lo demás esté bien.
- Un canal solo puede sonar una nota a la vez: dos efectos simultáneos necesitan dos
  canales distintos.

## 3. Ruido para impactos

```c
NR41_REG = 0x00;   /* longitud */
NR42_REG = 0xF3;   /* volumen 15 con caída */
NR43_REG = 0x55;   /* divisor y ancho del ruido */
NR44_REG = 0x80;   /* trigger */
```

`NR43` bajo = ruido más "metálico"; alto = más "sordo". Es el sonido de explosión
clásico.

## 4. Cómo está montado `sfx.c`

```c
void sfx_init(void);
void sfx_pickup(uint8_t level);   /* sube de tono con el nivel */
void sfx_pause(void);
void sfx_start(void);
void sfx_over(void);              /* canal de ruido */
void sfx_new_best(void);          /* arranca un arpegio */
void sfx_update(void);            /* avanzar el arpegio: una llamada por tick */
```

Detalles de diseño que conviene copiar:

- `sfx_init()` se llama una vez, antes del bucle principal.
- `sfx_update()` **no** bloquea: el arpegio del récord avanza un paso cada 6 ticks
  desde el tick de lógica, así que nunca se come un frame.
- El estado son dos bytes (`arp_note`, `arp_timer`). Cero RAM dinámica.
- Un efecto no debe llamar a `vsync()`: si lo hace, el juego se para mientras suena.

## 5. Música: qué hay y qué no

GBDK-2020 4.5.0 **no incluye** ningún reproductor de música. Lo habitual es
integrar un motor externo (por ejemplo hUGEDriver, que toca patrones `.uge`
exportados desde hUGETracker), pero ese motor **no está en este SDK ni se ha probado
en este entorno**: si lo necesitas, descárgalo aparte, añade sus `.c/.s` a
`sources` y sigue su documentación de `hUGE_init`/`hUGE_dosound`. Lo que sí está
verificado aquí es el camino de datos que ese motor necesitaría:

1. Exporta los datos a binario.
2. Comprime con `gbcompress` (ver §6).
3. Llama a `hUGE_dosound` **una vez por frame**, dentro del VBlank o justo después
   de `vsync()`, nunca en medio del dibujado.

## 6. Comprimir datos de audio (verificado)

```bash
gbcompress --alg=zx0 --cout --varname=test_data --bank=2 build/gz/test.bin build/gz/test.c
```

Genera:

```c
#pragma bank 2

#include <gbdk/platform.h>

BANKREF(test_data)

const unsigned char test_data[] = {
    0x5F, 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0xF2, 0x40, 0xD5, 0x55, 0x60
};
```

Opciones confirmadas: `--alg=zx0|rle|gb` (por defecto `gb`), `--cout`/`--cin`,
`--varname=`, `--bank=N` (1-511, solo con `--cout`), `-d` para descomprimir, `-v`
para traza.

Para leerlo en el juego, `<gb/gbdecompress.h>` ofrece
`gb_decompress(sour, dest)` y las variantes que escriben directo en VRAM:
`gb_decompress_bkg_data(first_tile, sour)`, `gb_decompress_sprite_data(...)`,
`gb_decompress_win_data(...)`. Recuerda que `dest` debe tener sitio: la función
descomprime **todo** sin límite.

**Trampa de bancos**: cualquier `.c` que empiece por `#pragma bank N` exige que el
ROM tenga al menos `N+1` bancos. Con `-Wm-ya1` y `#pragma bank 2` el enlazador
responde `error: ROM is too large for number of banks specified`; se resuelve
usando `-Wm-yoA` (autosize, que es lo que hace `"rom_banks": "auto"`) o fijando
`rom_banks` a un valor suficiente.

`assets.py` también sabe comprimir: añade entradas a `gbcompress` en `assets.json`
(`src`, `out`, `alg`, `varname`, `bank`) y el script llama a `gbcompress` por ti.
