# gbc-game — plantilla jugable de Game Boy Color

Proyecto mínimo pero completo: ROM de 32 KiB, MBC5+RAM+batería, CGB compatible
con DMG, doble velocidad, paletas CGB por tile, HUD, efectos de sonido y guardado
en SRAM. Sirve como punto de partida y como ejemplo de las decisiones que
documenta `gbc/reference/`.

- **Requisitos**: GBDK-2020 4.5.0 (`GBDK_HOME` o autodetección) y Python 3.9+.
- **No hace falta GNU Make**: la compilación la orquesta `gbc/scripts/build.py`.

## Compilar

```bat
build.bat                       :: compila a build\prism-pop.gbc
build.bat verify                :: compila + 15 comprobaciones
build.bat clean                 :: compilacion limpia
build.bat verify --frames 90 --screenshot build\shot.png   :: ademas captura
```

```sh
./build.sh  [verify|clean] [--verbose] [--profile size]
```

> `build.sh` es POSIX sh y no se ha podido ejecutar en esta máquina Windows (no hay
> shell POSIX utilizable: WSL sin distro y Git-Bash bloqueado por el sandbox). Está
> revisado a mano; la ruta equivalente en Windows, `build.bat`, sí está probada.

Equivalente directo, si prefieres llamar a los scripts a mano:

```bat
python ..\..\scripts\build.py .               :: compila
python ..\..\scripts\verify.py . --clean      :: verifica de extremo a extremo
python ..\..\scripts\assets.py .              :: reconvierte PNGs
python ..\..\scripts\check_gfx.py .           :: compara tiles .c contra el PNG
python ..\..\scripts\inspect_rom.py build\prism-pop.gbc
python ..\..\scripts\emu.py build\prism-pop.gbc --frames 120 --screenshot build\shot.png
```

Estas rutas `..\..\scripts` valen para la plantilla original. Si copias el proyecto
a otra carpeta, usa `build.bat`/`build.sh` (prueban `..\gbc`) o define
`GBC_AGENT` y sustituye `..\..` por `%GBC_AGENT%`.

Si acercas el paquete (`..\..\` en la plantilla original), `tools\check_gfx.py` es
un atajo que localiza el validador solo: `python tools\check_gfx.py [--asset hero]`.
Funciona aunque copies el proyecto a otra carpeta, siempre que exportes
`GBC_AGENT_HOME` a la raíz del paquete.

## Controles

| Tecla | Accion |
| --- | --- |
| Cruceta | mover al heroe (pasos de 2 px) |
| A | recolectar orbe adyacente / confirmar en game over |
| START | pausa |
| SELECT | borra la partida guardada (`save.c`) |

## Mapa de archivos

```
project.json        configuracion que leen los scripts (ROM, MBC, CGB, flags)
assets.json         manifiesto PNG -> .c (png2asset) y compresion (gbcompress)
gfx/*.png           arte indexado de 4 colores (fuente de la verdad)
src/main.c          arranque, paletas CGB, DMA de VRAM, bucle principal
src/game.h          contrato compartido: limites, indices de tile, OAM
src/player.c        movimiento + animacion del heroe
src/orbs.c          orbes, recogida y respawn
src/hud.c           marcador y tiempo (solo reescribe tiles si cambian)
src/sfx.c           efectos con los 4 canales de audio
src/save.c          guardado en SRAM con magic + checksum
src/gfx/*.c         generado: NO editar a mano
tools/gen_gfx.py    genera gfx/*.png y src/gfx/level.c (necesita Pillow)
tools/check_gfx.py  atajo: valida src/gfx/*.c contra gfx/*.png (delega en el paquete)
```

## Regenerar el arte

`tools/gen_gfx.py` dibuja todo el arte con código y vuelca el mapa de nivel a C,
así que el proyecto no depende de binarios opacos:

```bat
python tools\gen_gfx.py                 :: reescribe gfx\*.png y src\gfx\level.c
python ..\..\scripts\assets.py .        :: reconvierte los PNG a .c
python ..\..\scripts\check_gfx.py .     :: confirma que .c y PNG coinciden
```

Si solo quieres cambiar colores, el sitio es `BG_COLORS` / `SPR_COLORS` en
`tools/gen_gfx.py` **y** `bg_palettes` / `spr_palettes` en `src/main.c`: png2asset
numera el arte por luminancia (0 = color más claro, 3 = más oscuro), así que las dos
listas van en el mismo orden, de claro a oscuro. En los sprites el valor 0 es
transparente, por eso `SPR_COLORS[0]` es blanco.

## Que cambiar primero

| Quieres | Toca |
| --- | --- |
| otro tamaño/forma del campo | `FIELD_*` en `src/game.h` y `level_grid()` en `tools/gen_gfx.py` |
| más/menos orbes | `ORB_COUNT` en `src/game.h` y el array de `orbs.c` |
| otra velocidad de juego | `half ^= 1` en `main.c` (doble velocidad) o el paso en `player.c` |
| título y nombre del ROM | `title` y `rom` en `project.json` (máximo 11 caracteres alfanuméricos) |
| ROM solo para CGB | `"cgb": "only"` en `project.json` (`-Wm-yC`) |
| tamaño de ROM | `rom_banks` (`auto` = autosize) y `mbc` en `project.json` |

## Avisos que cuestan horas (ya resueltos aquí)

- Los sprites necesitan coordenadas OAM: `SPR_X(x) = x + 8`, `SPR_Y(y) = y + 16`.
- `HDMA5F_BUSY` significa **no activa**; tras un DMA general el registro vale 0xFF.
  Nunca esperes ese bit: el DMA general detiene la CPU hasta acabar.
- Con `LCDC` bit 4 = 0 el fondo se lee en `0x9000`, no en `0x8000`.
- png2asset no recorre el PNG en orden de lectura: agrupa celdas de `-sw`x`-sh`
  y dentro emite fila a fila. `check_gfx.py` lo verifica por ti.
- Un tile de 8x8 no puede usar más de 4 colores; una capa, más de 32.

Todo esto está explicado con detalle, y con el código que lo demuestra, en
`gbc/reference/`.
