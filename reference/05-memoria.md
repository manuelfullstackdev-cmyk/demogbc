# 05 — Memoria: bancos, MBC, SRAM y `romusage`

## 1. Mapa mental de la ROM

| Zona | Dirección | Qué hay | Cómo se accede |
| --- | --- | --- | --- |
| Banco 0 | `0x0000`-`0x3FFF` | Cabecera, código fijo, vectores | siempre visible |
| Banco conmutable | `0x4000`-`0x7FFF` | El resto del código y los datos | `BANK`/`__banked`, `SWITCH_ROM` |
| SRAM | `0xA000`-`0xBFFF` | Datos de partida | `ENABLE_RAM`, `SWITCH_RAM` |

Cada banco son **16 KiB** (0x4000). Un ROM de 32 KiB son 2 bancos; el máximo
habitual en MBC5 es 512 bancos = 8 MiB.

## 2. Tipo de cartucho

`project.json` → `-Wl-yt0xNN` → byte `0x147` del ROM. Alias aceptados:

| Alias | Byte | RAM |
| --- | --- | --- |
| `none`, `rom` | `0x00` | no |
| `rom+ram+batt` | `0x09` | 8 KiB |
| `mbc1`, `mbc1+ram`, `mbc1+ram+batt` | `0x01`-`0x03` | según alias |
| `mbc3`, `mbc3+ram+batt` | `0x11`-`0x13` | hasta 32 KiB |
| `mbc5`, `mbc5+ram`, `mbc5+ram+batt` | `0x19`-`0x1B` | hasta 128 KiB |
| `mbc5+rumble+ram+batt` | `0x1E` | con motor |

`ram_banks` escribe el byte `0x149`: `0` → sin RAM, `1` → 8 KiB, `2` → 32 KiB (son
los valores reales del hardware, no bancos de 8 KiB lineales). Ojo: `ram_banks: 1`
genera `-Wm-ya1` y el byte `0x149 = 0x02` (8 KiB). `verify.py` compara el resultado
con lo pedido, así que si el mapeo no te cuadra lo verás en la salida.

Elige **MBC5** para juegos nuevos: soporta 512 bancos sin rarezas y es lo que
esperan los emuladores y los cartuchos flash actuales. MBC1 es útil si quieres
compatibilidad con hardware antiguo, pero tiene el límite de 2 MiB y el bug de los
bancos 0x20/0x40/0x60.

## 3. `autobank`: repartir código sin pensarlo

Con `"autobank": true` se pasan `-autobank -Wb-ext=.rel`; `bankpack` reparte las
funciones que declaran `BANKREF`/`BANKED` entre los bancos y rellena los huecos. Para
que una función viva en un banco y se pueda llamar desde cualquier sitio:

```c
#include <gbdk/platform.h>

BANKREF(mi_modulo)                 /* en el .c */
void BANKED mi_funcion(void);      /* en el .h o en el .c */
```

```c
extern void mi_funcion(void) BANKED;  /* quien la llama */
```

Reglas:

- Una función `BANKED` **no** puede llamar a otra del mismo banco sin que el
  compilador lo sepa; si no, el enlazador falla con `stock overflow` o similar.
- Las tablas de datos grandes van con `#pragma bank N` (número fijo) o con
  `BANKREF`. Fijar banco a mano es más rápido de entender y más fácil de romper: si
  el ROM no tiene al menos N+1 bancos, `lcc` responde `error: ROM is too large for
  number of banks specified`.
- Las interrupciones (`ISR`) deben estar en el banco 0 o usar `BANKED` con cuidado:
  no puedes cambiar de banco en medio de una ISR sin guardar el estado.

## 4. `romusage`: el termómetro

```bash
romusage build/prism-pop.map -sJ        # JSON con el desglose
romusage build/prism-pop.map -Q         # solo lo importante
```

`-sJ` es el modo JSON (con `-J` a secas falla). `inspect_rom.py` y `build.py` ya lo
llaman y muestran barras por banco:

```
banco 0  [########....]  9855/16384 B (60.1%)
banco 1  [###.........]  5532/16384 B (33.8%)
```

`build.py` avisa cuando un banco pasa del 90 % y `verify.py` falla si se pasa del
100 % (`--max-bank-fill`, por defecto 100).

Para bajar el tamaño, en orden de rentabilidad:

1. `"profile": "size"` (`-Wf--opt-code-size`).
2. Comprimir tablas grandes con `gbcompress` (`--alg=zx0` suele ganar a `gb`).
3. Reutilizar tiles en vez de duplicarlos (`--nodedupe` de `png2hicolorgb`, o
   simplemente no dibujar el mismo tile dos veces).
4. Mover datos a bancos con `#pragma bank` para repartir la carga.
5. Quitar `printf`/`gotoxy` de depuración: arrastran la fuente y la consola.

## 5. Guardar partida en SRAM

`src/save.c` es el patrón mínimo y funciona en hardware real (MBC5+RAM+batería):

```c
static volatile uint8_t *const sram = (volatile uint8_t *)0xA000u;

ENABLE_RAM;      /* escribe 0x0A en 0x0000 */
SWITCH_RAM(0);   /* banco de SRAM 0 */
sram[0] = 0x50;  /* 'P' */
...
DISABLE_RAM;     /* escribe 0x00 en 0x0000 */
```

Buenas costumbres que evitan perder partidas:

- Escribe un **magic** ("PZ") y una **versión** de formato; si cambia el formato,
  sube la versión y descarta los datos viejos.
- Añade un **checksum** (aquí un XOR simple). La SRAM nueva se lee como `0xFF` en
  todos los bytes: sin checksum, un juego recién comprado cree que el récord es
  65535.
- `ENABLE_RAM`/`DISABLE_RAM` rodean **cada** acceso; si no, en hardware real el
  acceso a `0xA000` va a parar a otra cosa.
- No guardes en cada frame: gasta batería y desgasta la SRAM. Guarda al perder, al
  cambiar de nivel o al pausar.

## 6. Qué mirar cuando el ROM deja de caber

| Síntoma | Causa probable | Arreglo |
| --- | --- | --- |
| `error: ROM is too large for number of banks specified` | `#pragma bank N` con menos de N+1 bancos | `rom_banks: auto` (`-Wm-yoA`) o subir `rom_banks` |
| `bank overflow` / `stock overflow` | Un banco se pasó de 16 KiB | `profile: size`, comprimir, repartir |
| El juego se cuelga al llamar a una función nueva | Función `BANKED` llamada sin `BANKED` en la declaración | Añadir `BANKED` en el prototipo |
| Datos basura al leer una tabla | Tabla en banco conmutable sin `SWITCH_ROM` | `SWITCH_ROM(BANK(tabla))` antes de leer |
