# 06 — Verificación: que el ROM funciona, no que compila

Compilar solo demuestra que el código es válido en C. Aquí se comprueba que el ROM
tiene cabecera legal, que los assets son los que se dibujaron, que los bancos no
revientan y que el juego **pinta algo** al ejecutarse.

## 1. Una orden

```bash
python scripts/verify.py .                       # estático, sin emulador
python scripts/verify.py . --frames 90           # + emulación
python scripts/verify.py . --clean --frames 90 --screenshot build/shot.png
python scripts/verify.py . --strict              # los warnings son errores
python scripts/verify.py . --no-build            # reutiliza el ROM existente
python scripts/verify.py . --json                # salida para máquinas
python scripts/verify.py . --brief               # solo fallos/avisos + resultado
```

Códigos de salida: `0` todo correcto, `1` algún chequeo duro falló, `2` fallo blando
(algo opcional no estaba disponible: por ejemplo un emulador externo).

## 2. Las 17 comprobaciones, en orden

| Chequeo | Qué hace | Falla cuando |
| --- | --- | --- |
| `build` | Lanza `build.py` y comprueba que existe el ROM | Error de compilación o enlace |
| `assets_png` | `assets.py --check`: valida los PNG del manifiesto | PNG corrupto, ≤4 colores por tile, ≤32 por capa |
| `tiles_vs_png` | `check_gfx.py`: compara `.c` con PNG byte a byte (dentro del proyecto: `tools/check_gfx.py`) | Regeneraste el arte y no reconvertiste (o al revés) |
| `logo_nintendo` | Compara `0x104`-`0x133` con el logo oficial | Cabecera tocada a mano |
| `checksum_header` | Recalcula el checksum de `0x134`-`0x14C` | Cabecera modificada sin recalcular |
| `checksum_global` | Suma de todos los bytes del ROM | ROM truncado o parcheado |
| `tamano_declarado` | Tamaño real vs. byte `0x148` | `rom_banks` no cuadra con lo usado |
| `flag_cgb` | Byte `0x143` vs. `project.json` | Pides `only` y obtienes `compat`, o al revés |
| `mbc` | Byte `0x147` vs. `mbc` | Alias mal escrito |
| `ram_cartucho` | Byte `0x149` vs. `ram_banks` | RAM declarada de más o de menos |
| `bancos_no_llenos` | Ningún banco supera el 100 % | Un banco desbordado |
| `margen_bancos` | Avisa si un banco pasa del 90 % | Falta poco para el desborde |
| `romusage` | Ejecuta `romusage -sJ` y cuenta regiones | `.map` ausente (falta `-Wl-j`) |
| `sin_warnings` | Lee los warnings de `build_report.json` | Duro solo con `--strict` |
| `vram_vblank` | `check_vram.py`: compara la pantalla con la VRAM bloqueada fuera del VBlank | Aviso si hay escrituras ilegales; no bloquea |
| `emulador` | Ejecuta `emu.py` N frames y mira el estado | LCD apagada, pantalla de un solo color, excepción |

Salida real del proyecto de ejemplo:

```
Verificacion de prism-pop.gbc:
  [OK  ] build
  [OK  ] assets_png  (PNGs validos)
  [OK  ] tiles_vs_png  (42 tiles iguales al PNG)
  [OK  ] logo_nintendo  (0x104-0x133)
  [OK  ] checksum_header  (0x3C)
  [OK  ] checksum_global  (0x5585)
  [OK  ] tamano_declarado  (32768 B vs 32768 B)
  [OK  ] flag_cgb  (0x80 (CGB enhanced (corre en DMG)))
  [OK  ] mbc  (0x1B (MBC5+RAM+BATTERY) esperado 0x1B)
  [OK  ] ram_cartucho  (1 bancos declarados, 1 configurados)
  [OK  ] bancos_no_llenos
  [OK  ] margen_bancos
  [OK  ] romusage  (2 regiones analizadas)
  [OK  ] sin_warnings
  [OK  ] emulador  (gbemu: LCDC 0xC3 | doble velocidad | 9 sprites | 63 colores)
          nota: gbemu no es ciclo-exacto (sin audio ni timing exacto): este chequeo cubre
          LCD, OAM, paletas y doble velocidad; para timing y audio usa PyBoy o hardware real

RESULTADO: OK
```

La línea `nota:` sale sola cuando el backend que respondió declara límites
(`emu.py` devuelve `limitations`). Es la forma de que nadie lea 「emulador OK」 y
crea que el audio o el *timing* también están comprobados: `gbemu` valida estado de
hardware (LCDC, OAM, paletas, doble velocidad), no ciclos.

## 3. Emulación: tres backends

`emu.py` intenta, por este orden, y se queda con el primero que funcione:

| Backend | Requisito | Qué aporta | Límites |
| --- | --- | --- | --- |
| `pyboy` | `pip install pyboy` | Emulación precisa, lectura de memoria | No está instalado aquí (PyPI inalcanzable) |
| `gbemu` | incluido, sin dependencias | CPU SM83, PPU, MBC1/MBC5, SRAM, paletas CGB, captura PNG | Sin audio, *timing* aproximado |
| `binary` | `--emulator <ruta>` | Usa tu emulador de línea de órdenes | Depende de sus flags |

```bash
python scripts/emu.py build/juego.gbc --frames 60
python scripts/emu.py build/juego.gbc --frames 60 --screenshot build/shot.png
python scripts/emu.py build/juego.gbc --backend gbemu --frames 120 --json
python scripts/emu.py build/juego.gbc --backend pyboy    # -> aviso, exit 2
```

Salida típica:

```
Backend   gbemu
OK        True
Duracion  0.61s (60 frames)
LCDC      0xC3 (LCD on)
Doble vel si
Sprites   9 en pantalla
Colores   78 distintos en pantalla
```

`gbemu` falla a propósito en dos casos que siempre indican un bug real: `LCDC` con el
bit 7 a 0 (el juego nunca encendió la pantalla) y un único color en pantalla (todo
negro o todo blanco).

## 4. Comprobar estado de hardware; los símbolos son opcionales

Regla de este agente: se verifica lo observable. Ejemplos de aserciones que se
hicieron durante el desarrollo con `gbemu` como librería:

```python
from gbemu import GB

gb = GB(open("build/prism-pop.gbc", "rb").read())
gb.run_frames(40)                       # el mapa se escribe a partir del frame ~40

assert gb.io[0x40] & 0x80               # LCD encendida
assert gb.double_speed                  # cpu_fast() aplicado
assert gb.vram[0][0x1000] != 0          # hay tiles de fondo en 0x9000
assert len([s for s in gb.sprites() if -8 < s["y"] < 144]) >= 5
assert len({tuple(p) for p in gb.render()}) > 8
```

(El índice del array es la dirección menos `0x8000`, así que `0x9000` es
`gb.vram[0][0x1000]`; `gb.vram[1]` es el banco de atributos y tiles extra.)

Por eso `gbemu.py` expone `gb.io`, `gb.vram`, `gb.sprites()`, `gb.render()`,
`gb.bg_tile(x, y)`, `gb.palette_rgb(...)` y `write_png()`: permiten afirmar cosas
sobre VRAM/OAM/paletas sin necesidad de `.noi` ni de un emulador externo.

**Cuidado con los tiempos**: el juego no dibuja el mapa en el frame 10; lo hace
después de cargar tiles y construir los atributos (≈40 frames). Si una aserción
falla, primero sube el número de frames y mira la captura. Y si la captura es de una
transición, avanza 2–4 frames después del cambio de estado: el frame exacto puede
ser anterior al `*_draw()`.

### Forzar estados límite con el `.noi`

Para probar “falta un pan”, “la puerta está abierta” o “la victoria” sin jugar la
partida entera, `gbemu` puede leer y escribir variables globales. El `.noi` que deja
`build.py` junto al ROM trae sus direcciones:

```python
from gbemu import GB

gb = GB(open("build/juego.gbc", "rb").read())
gb.run_frames(120)              # deja que el juego inicialice su estado
gb.wram0[0x0DF] = 23           # delivered = 23; offset sacado del .noi
# ... mover al jugador hasta la ofrenda y depositar ...
assert gb.wram0[0x0DF] == 24
```

Los arrays `static` (el cuerpo de la serpiente, por ejemplo) **no** aparecen en el
`.noi`; no muevas la serpiente escribiendo solo `snake_x`/`snake_y`. Fuerza el estado
público que sí está exportado y deja que la lógica haga el resto. Si cambia el mapa de
memoria, vuelve a mirar el `.noi`: los offsets no son contrato.

## 5. Probar reglas: autoplay y una línea por escenario

Una captura demuestra que se ve algo, no que se pueda ganar. Para la lógica, escribe
un test en `tools/` (nunca en `build/`, que `--clean` borra) y usa `gbemu` como
librería:

1. Calcula una ruta con BFS sobre las celdas libres.
2. Traduce cada paso a `gb.set_keys([...])` + `gb.run_frames(1)`.
3. Fuerza el estado cercano al objetivo con el `.noi` (por ejemplo, 23 panes).
4. Comprueba el resultado con `wram0`, `bg_tile(x, y)` y `gb.sprites()`.
5. Imprime **una línea**: `WIN iter 32 state 2 delivered 24 score 500 carry 0`.

Ese formato permite pegar el resultado en la respuesta sin volcar trazas. Los tests
de OFRENDA SNAKE (`tools/test_win.py`, `tools/test_door.py`) son el modelo: el
primero gana la partida en 32 iteraciones; el segundo espera los estados de puerta y
comprueba los slots OAM 9/10.

## 6. Qué NO comprueba esta cadena

- **Audio**: `gbemu` no emula la APU. Los efectos se validan compilando y
  escuchando en un emulador de verdad o en hardware.
- **Timing exacto**: sirve para detectar bloqueos y estados imposibles, no para
  medir ciclos.
- **Partidas guardadas entre sesiones**: la SRAM se emula dentro de la ejecución;
  la persistencia real depende del cartucho.
- **Jugabilidad completa**: el autoplay BFS cubre reglas y estados límite, no la
  diversión, el *feel* ni el equilibrio. Eso se prueba jugando.

Cuando algo de eso importe, complementa con un emulador de escritorio y, si puedes,
con hardware real mediante un cartucho flash.

## 7. Lo que `gbemu` no ve: escrituras a VRAM fuera del VBlank

`gbemu` acepta cualquier escritura a `0x8000`-`0x9FFF` en cualquier momento. El
hardware no: durante el modo 3 del PPU (mientras dibuja) la escritura se descarta
sin aviso, así que un juego que pinta celda a celda en mitad del frame se ve bien
en el emulador y sale con letras a medias y bloques sueltos en consola. No es un
fallo raro: es el que peor se diagnostica porque las capturas del emulador salen
perfectas.

`check_vram.py` ejecuta el ROM dos veces con la misma secuencia de entradas, una
de ellas descartando las escrituras de CPU a VRAM con la LCD encendida, y
compara la pantalla:

```bash
python scripts/check_vram.py <proyecto>            # proyecto (busca build/<rom>)
python scripts/check_vram.py build/juego.gbc --frames 300
```

```
ROM        build/juego.gbc
Frames     310
Pantalla   0 pixeles distintos de 144
Escrituras 0 a VRAM con la LCD encendida

RESULTADO: OK (la VRAM solo se toca cuando el PPU lo permite)
```

Códigos: `0` limpio, `1` la pantalla cambia (corrupción real: hay que pintar en
WRAM y volcar en el VBlank), `2` la pantalla coincide pero hay escrituras
descartadas (riesgo de parpadeos). El patrón que funciona: mapa completo en WRAM
y `hud_flush()` al principio del VBlank, unas filas por frame; los cambios de
pantalla, con la LCD apagada y un volcado completo.

Un detalle del emulador que afecta a los tests: con la LCD apagada el contador
`gb.frames` no avanza, así que `run_frames(1)` puede quedarse esperando. Si el
juego hace `DISPLAY_OFF` para un cambio atómico, espera a `gb.io[0x40] & 0x80`
antes de capturar.
