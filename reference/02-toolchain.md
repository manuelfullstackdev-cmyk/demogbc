# 02 — Toolchain: lcc, flags y `project.json`

GBDK-2020 llama a SDCC (target `sm83`) a través de `bin/lcc.exe`. No hace falta
`make` ni un Makefile: `scripts/build.py` construye la línea de `lcc` a partir de
`project.json` y de los fuentes del proyecto.

## 1. Anatomía de una compilación real

Esta es la línea exacta que produce el ROM de ejemplo, y está verificada en este
entorno:

```
bin\lcc.exe -Wm-yc -Wl-yt0x1B -Wm-ya1 -Wm-yoA -Wm-ynPRISMPOP
           -autobank -Wb-ext=.rel -Wl-j -Wf--opt-code-speed -Isrc
           -tempdir=build\.tmp -o build\prism-pop.gbc
           src\main.c src\player.c src\orbs.c src\hud.c src\sfx.c src\save.c
           src\gfx\tileset.c src\gfx\level.c src\gfx\hero.c src\gfx\orb.c
```

| Flag | Efecto | Comprobado |
| --- | --- | --- |
| `-Wm-yC` / `-Wm-yc` | Byte `0x143` = `0xC0` (solo CGB) / `0x80` (compatible) | sí, leído del ROM |
| `-Wl-yt0x1B` | Tipo de cartucho (MBC5+RAM+batería) | sí, byte `0x147` |
| `-Wm-ya1` | Tamaño de RAM del cartucho (aquí 8 KiB) | sí, byte `0x149` |
| `-Wm-yoA` | Tamaño de ROM automático (`-Wm-yoN` lo fija) | sí, 32 KiB |
| `-Wm-ynNAME` | Título del ROM, máx. 11 caracteres **sin espacios** | sí |
| `-autobank -Wb-ext=.rel` | Reparte funciones entre bancos con `bankpack` | sí |
| `-Wl-j` | Genera `.noi` y `.map` (los usa `romusage`) | sí |
| `-Wf--opt-code-speed` | Optimiza por velocidad (alternativa: `-Wf--opt-code-size`) | sí |
| `-I<dir>` | Directorio de cabeceras | sí |
| `-DKEY=VALUE` | Define de preprocesador | sí |
| `-tempdir=<dir>` | Mueve los `.asm` temporales a un directorio propio | **necesario en esta máquina** |

`-Wl-j` y `-Wf--opt-*` van con `-Wl`/`-Wf` porque `lcc` los reenvía al enlazador y
al compilador respectivamente.

### Trampas del entorno

- **`%TEMP%` restringido**: si el proceso no puede escribir en el temporal del
  sistema, SDCC falla con `error 257: Failed to open output file '...lccNNN.asm'
  (Permission denied)`. `build.py` siempre pasa `-tempdir=build/.tmp`, así que
  compila igual bajo sandbox. Si llamas a `lcc` a mano, pasa `-tempdir`.
- **`--max-allocs-per-node` no se puede usar desde lcc**: SDCC responde
  `error 194: Bad integer argument`. Si necesitas ese ajuste, invoca `sdcc`
  directamente; aquí queda documentado como no disponible.
- **Rutas con espacios**: `lcc` se lleva mal con argumentos partidos; por eso el
  título se sanea a alfanuméricos y los scripts usan rutas absolutas.
- **`lcc -help` sale con código 1** y escribe la ayuda en stderr. No es un error.

## 2. `project.json`

```json
{
  "name": "PRISMPOP",
  "rom": "prism-pop.gbc",
  "title": "PRISMPOP",
  "cgb": "compat",
  "mbc": "mbc5+ram+batt",
  "ram_banks": 1,
  "rom_banks": "auto",
  "autobank": true,
  "profile": "speed",
  "sources": ["src"],
  "includes": ["src"],
  "defines": {},
  "assets": "assets.json"
}
```

| Clave | Valores | Notas |
| --- | --- | --- |
| `rom` | nombre de archivo | Se fuerza a `build/`; la extensión puede ser `.gbc` o `.gb` |
| `title` | texto | Se sanea a `[A-Z0-9]`, máx. 11; se escribe en `0x134` |
| `cgb` | `only` \| `compat` \| `dmg` | `dmg` no pasa ningún flag |
| `mbc` | alias (`mbc5`, `mbc1`, `mbc5+ram+batt`, ...) o número `0x1B` | Tabla en `gbc_common.CARTRIDGE_TYPES` |
| `ram_banks` | entero | `0` = sin RAM; cada banco son 8 KiB |
| `rom_banks` | `auto` o entero | `auto` = `-Wm-yoA` |
| `autobank` | `true`/`false` | `-autobank` + `-Wb-ext=.rel` |
| `profile` | `speed` \| `size` \| `balanced` | `balanced` no pasa `-Wf--opt-*` |
| `sources` | lista de archivos o directorios | Los directorios se recorren buscando `*.c` y `*.s` |
| `includes` | lista de directorios | Cada uno genera un `-I` |
| `defines` | objeto | `{"DEBUG": true}` → `-DDEBUG`; `{"N":3}` → `-DN=3` |
| `assets` | ruta | Manifiesto para `assets.py` |

`ram_banks` y `mbc` deben ser coherentes: `verify.py` compara el byte `0x149` del
ROM con `ram_banks` y falla si no coinciden.

## 3. Perfiles de optimización

| Perfil | Flag | Cuándo |
| --- | --- | --- |
| `speed` | `-Wf--opt-code-speed` | Gameplay con muchos cálculos por frame |
| `size` | `-Wf--opt-code-size` | ROM casi llena o muchos assets |
| `balanced` | ninguno | Depurar: menos optimización, menos sorpresas |

Cambiar de perfil cambia el tamaño del binario en cientos de bytes, así que úsalo
junto con `romusage` (`05-memoria.md`), no a ojo.

## 4. Qué escribe `build.py`

- `build/<rom>` — el ROM.
- `build/build_report.json` — tamaño, bancos, cabecera, configuración usada,
  segundos, ocupación por banco y **cualquier línea con `warning`/`error`** que
  haya soltado el compilador.
- `build/.tmp/` — temporales de SDCC (se puede borrar).
- Con `--keep-temps` se conservan `.asm`/`.lst`; en ese caso el script quita
  `-Wl-j` (no tiene sentido pedir `.map` de un enlazado que no se guarda).

## 5. Herramientas del SDK que se usan

| Herramienta | Para qué | Invocación verificada |
| --- | --- | --- |
| `lcc` | Compilar/enlazar | ver arriba |
| `png2asset` | PNG → `.c` de tiles/metasprites | `png2asset in.png -tiles_only -o out.c` |
| `png2hicolorgb` | Imagen a color completo CGB (hasta 128 colores en pantalla) | `png2hicolorgb in.png --csource --bank=2` (1.4.2) |
| `gbcompress` | Comprimir binarios (gb, rle, zx0) | `--alg=zx0 --cout --varname=X --bank=2 in out.c` |
| `romusage` | Ocupación por banco/región | `romusage build/x.map -sJ` (JSON), `-Q` para callar |
| `ihxcheck` | Validar el `.ihx` | necesita el `.ihx`, no el `.gbc` |
| `bankpack` | Empaquetar bancos (lo llama `-autobank`) | indirecto |
| `makebin`/`packihx` | Conversión de formatos | indirecto |

`Sdk.tool("nombre")` resuelve `bin/nombre.exe` o `bin/nombre` y falla con un
mensaje claro si GBDK no está donde se espera.
