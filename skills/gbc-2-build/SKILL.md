---
name: gbc-2-build
description: Etapa 2 (build) del pipeline gbc: compilar con lcc/SDCC desde project.json, elegir perfil de optimización, repartir bancos y validar la cabecera del ROM. Úsala cuando haya que compilar, arreglar errores de enlazado o de banco, cambiar MBC/CGB/RAM/título, o comprobar que el .gbc es de hardware real.
---

# Etapa 2 — build

Convierte fuentes y arte en una ROM legal. No se salta la etapa 1: el arte ya
debe estar aceptado.

## Entradas y salidas

| Entrada | Salida que se acepta |
| --- | --- |
| `src/`, `project.json`, `assets.json`, `build/` | ROM nueva + `build/gates/build.log` |

## `project.json` — lo que se toca

| Clave | Valores | Ojo |
| --- | --- | --- |
| `rom` | `nombre.gbc` | se fuerza a `build/` |
| `title` | texto | se sanea a `[A-Z0-9]`, máx. 11, sin espacios |
| `cgb` | `only` \| `compat` \| `dmg` | `only` pone `0x143 = 0xC0` y no corre en DMG |
| `mbc` | `mbc5`, `mbc1`, `mbc5+ram+batt`, `0x1B`… | con RAM debe haber `ram_banks` coherente |
| `ram_banks` | entero | 0 = sin RAM; cada banco 8 KiB |
| `rom_banks` | `auto` o entero | **`auto` si hay `#pragma bank N`** |
| `autobank` | `true`/`false` | `-autobank` + `-Wb-ext=.rel` |
| `profile` | `speed` \| `size` \| `balanced` | ver tabla |
| `sources` / `includes` | listas | los directorios se recorren buscando `*.c`/`*.s` |
| `defines` | objeto | `{"N":3}` → `-DN=3` |

## Compilar

```bash
python gbc/scripts/build.py <proyecto>                  # perfil de project.json
python gbc/scripts/build.py <proyecto> --clean          # borra build/ y compila
python gbc/scripts/build.py <proyecto> --profile size   # ROM casi llena
python gbc/scripts/build.py <proyecto> --json           # build_report por stdout

python gbc/scripts/inspect_rom.py <proyecto>/build/<rom>.gbc   # cabecera y checksums
python gbc/scripts/gate.py <proyecto> run build
```

| Perfil | Flag | Cuándo |
| --- | --- | --- |
| `speed` | `-Wf--opt-code-speed` | gameplay con cálculo por frame |
| `size` | `-Wf--opt-code-size` | ROM llena o muchos assets |
| `balanced` | ninguno | depurar, menos sorpresas |

`build.py` escribe `build/build_report.json` con tamaño, bancos, cabecera,
ocupación por banco y líneas con `warning`/`error`. Ahí se mira si un banco pasa
del 90 % antes de que reviente.

## Cabecera: la genera `makebin`, no se parchea

- Logo Nintendo `0x0104`–`0x0133` y checksum `0x014D` los recalcula `makebin`.
- Un `.gbc` editado a mano arranca en emulador y se queda en el logo en consola
  real. Título, CGB, MBC y RAM se cambian en `project.json` y se recompila.
- `inspect_rom.py` debe imprimir `Logo OK` y checksum de cabecera correcto.

## Errores que salen aquí

| Síntoma | Causa | Arreglo |
| --- | --- | --- |
| `error 257 ... Permission denied ... lccNNN.asm` | `%TEMP%` restringido | deja que `build.py` pase `-tempdir` (no llames a `lcc` a mano) |
| `hud.asm:NNN: Error: <a> Invalid Addressing Mode` sin archivo | aritmética de 32 bits → SDCC emite `adc hl, de` | haz la cuenta en 16 bits con tope explícito |
| `ROM is too large for number of banks` | `rom_banks` fijo con `#pragma bank` | `"rom_banks": "auto"` + `autobank` |
| `?ASlink-Warning-Undefined Global` | fuente no listada | añade el `.c` a `sources` o mete el directorio |
| `multiple definition of ...` | misma función en dos fuentes | quita la copia, no las cabeceras |
| ROM compila y no arranca en hardware | cabecera parcheada o CGB en DMG | recompila desde `project.json`; `cgb: "compat"` si debe correr en DMG |
| `verify`: `ram_cartucho` falla | `mbc` sin RAM o `ram_banks` incoherente | ajusta ambos y recompila |

## Presupuesto por frame (medido en TETRIS, GBDK 4.5.0)

Un frame son 70.224 ciclos y la lógica debe caber con holgura. Lo que cuesta cada
cosa, medido con `DIV_REG` (16 kHz: 1 tick = 256 ciclos):

| Operación | Coste | Consecuencia |
| --- | --- | --- |
| `array[i]` con índice de 16 bits, por celda | 400–800 ciclos | 180 celdas por frame = 2 frames enteros |
| `%` o `/` de 16 bits (`__moduint`/`__divuint`) | ~8.000 ciclos | 15 dígitos de HUD = 2 frames |
| Suma/resta de 32 bits | ~1.000 ciclos y riesgo de `adc hl, de` | rompe el enlace |

Reglas prácticas: pinta el fondo en WRAM y vuelca en el VBlank por filas (6 por
frame como mucho), no repintes más de ~90 celdas por frame, calcula dígitos con
restas y potencias de 10, y descompón formas con bucles `r`/`c` en vez de
`i % n`. Si un tick dura más de un frame se pierden pulsaciones y el juego se
siente pesado; mide antes de suponer.

## Cómo se acepta

Enseña el resultado de `build.py` (ROM, bytes, bancos, avisos) y el `Logo OK` de
`inspect_rom.py`; nombra la ruta exacta y **para**. La aceptación
(`gate.py accept build`) es del usuario. La ROM tiene que ser más nueva que el
inicio de la etapa: el gate lo comprueba.
