# TETRIS DEMO (GBC) — notas de entrega

Tetris de una pantalla, sin scroll, escrito en C con GBDK-2020 4.5.0. Todo el
juego vive en la capa de fondo: no usa ni un sprite, así que el límite de
10 sprites por línea nunca entra en juego.

El mapa de fondo se construye en WRAM y se vuelca a VRAM por DMA dentro del
VBlank. El juego **no escribe VRAM desde la CPU con la LCD encendida**: en
hardware real esas escrituras se descartan y la pantalla sale a medias.

## ROM

| Dato | Valor |
| --- | --- |
| Ruta | `build/tetris-demo.gbc` |
| Tamaño | 32.768 B (2 bancos de 16 KiB) |
| Título | `TETRISDEMO` |
| CGB | `0xC0` (solo Game Boy Color) |
| Cartucho | `0x1B` MBC5+RAM+BATERIA (8 KiB de SRAM para el récord) |
| Checksums | header `0x76`, global `0xA4BD` |
| Ocupación | banco 0: 8.433/16.384 B (51,5 %); WRAM ~2,3 KiB |
| Logo Nintendo | OK (`0x104-0x133`) |

## Controles

| Botón | Acción |
| --- | --- |
| ← → | mover (DAS 14 frames, repetición cada 3) |
| ↓ | bajar (1 punto por celda) |
| ↑ | girar a la derecha |
| B | girar a la izquierda |
| A | caída instantánea (2 puntos por celda) |
| START | pausa / empezar / volver al título |

## Reglas

- Campo 10x18; la pieza nace en `x=3, y=0` y game over si no cabe.
- Bolsa de 7: cada pieza sale una vez antes de repetir; barajado con xorshift
  sembrado desde `DIV` (16 kHz), que no está inicializado al arrancar.
- Puntuación: 100/300/500/800 × nivel; nivel = 1 + líneas/10 (máximo 10);
  gravedad de 48 frames por celda en el nivel 1 a 6 en el 10.
- Pestillo de 12 frames con hasta 8 reinicios por movimiento.
- Borrado con parpadeo de 18 frames; la fila se pinta en blanco (`T_FLASH`)
  antes de compactar el tablero.
- Récord en SRAM: `'T' 'D' 0x01 valor16 checksum`; si el checksum no cuadra se
  ignora y se empieza en 0.

## Pantalla (20x18 tiles de 8x8)

| Zona | Celdas | Contenido |
| --- | --- | --- |
| Campo | x 0-9, y 0-17 | 10x18 bloques, un tile por celda |
| Separador | x 10 | `T_SEP` |
| Panel | x 11-19 | SCORE / LEVEL / LINES / NEXT / HI |

## Pintado: mapa en WRAM + DMA en VBlank

`hud.c` mantiene el mapa completo en WRAM: 576 B de tiles y 576 B de atributos
(18 filas x 32 columnas, el paso real del mapa de VRAM). Todo el juego dibuja
ahí con `put_tile()`. Una vez por frame, justo después de `vsync()`,
`hud_flush()` empuja **hasta 6 filas sucias**, de abajo arriba, con dos DMA
generales de 32 B por fila (tiles y atributos). Al arrancar, con la LCD apagada,
se vuelca el mapa entero; los cambios de pantalla (título ↔ partida, game over)
se hacen con la LCD apagada y un volcado completo, para que no se vea un barrido
a medias.

Por qué así:

- la VRAM solo acepta escrituras de la CPU en VBlank y modo 0; escribir durante
  el modo 3 se pierde sin error;
- 1.152 B (mapa completo) no caben con holgura en los ~4.500 ciclos del VBlank,
  así que el volcado va por filas con presupuesto y lo que no entra queda
  marcado para el frame siguiente;
- el DMA general lo ejecuta el controlador, no la CPU, y no exige que la lógica
  esté en VBlank.

El repintado lógico es incremental: solo se reescriben las filas del tablero que
cambian y las 8 celdas de la pieza y su fantasma. Repintar las 180 celdas cada
frame costaba ~150.000 ciclos (dos frames) porque SDCC indexa fatal.

`tools/test_vram.py` comprueba la invariante: ejecuta el ROM descartando toda
escritura de CPU a 0x8000-0x9FFF con la LCD encendida y compara la pantalla,
píxel a píxel, con la ejecución normal.

## Tiles y paletas

`tools/gen_tiles.py` dibuja una hoja de 64x48 con **cuatro** colores y 48 tiles
en este orden (el índice es la constante):

| Índice | Tile |
| --- | --- |
| 0 | celda vacía (punto de rejilla) |
| 1 | bloque (luz/cuerpo/sombra) |
| 2 | fantasma (contorno) |
| 3 | flash de línea |
| 4 | separador vertical |
| 5 | fondo del panel |
| 6-15 | dígitos 0-9 |
| 16-41 | letras A-Z |
| 42-47 | relleno (png2asset los deduplica) |

El PNG sólo aporta la forma (valores 0-3); el color lo pone la paleta CGB de la
celda: paleta 0 = panel/texto, paletas 1-7 = las siete piezas. En las paletas de
pieza la entrada 0 es el azul del tablero, así que las esquinas del bloque y el
hueco del fantasma se funden con el fondo.

## OAM

No se usa. Los 40 slots quedan ocultos con `hide_sprites_range(0, 40)`; el
emulador informa `0 sprites`, que es lo esperado.

## Mapa de WRAM (del `.noi`)

| Símbolo | Dirección | Bytes |
| --- | --- | --- |
| `game_state` | `0xC381` | 1 |
| `score` | `0xC382` | 2 |
| `best` | `0xC384` | 2 |
| `lines_total` | `0xC386` | 2 |
| `level` | `0xC388` | 1 |
| `field_dirty` | `0xC389` | 1 |
| `score_dirty` | `0xC38A` | 1 |
| `board` | `0xC3DC` | 180 (10x18, 0 = vacío, 1-7 = pieza) |

`board` no es `static` a propósito: `tools/test_rules.py` lo escribe por esa
dirección para forzar estados límite sin jugar la partida. El mapa de vídeo
(`map_tile`/`map_attr`) sí es estático: no hace falta tocarlo desde fuera.

## Pipeline

```bash
# arte (Pillow del runtime de DSH) y conversión
python tools/gen_tiles.py
python ../scripts/assets.py . --force

# compilación y verificación
python ../scripts/build.py .
python ../scripts/verify.py . --frames 90 --screenshot build/shot.png

# pruebas de reglas, de VRAM y capturas de QA
python tools/test_rules.py build/tetris-demo.gbc
python tools/test_vram.py build/tetris-demo.gbc
python tools/shots.py build/tetris-demo.gbc --outdir scratch
```

`GBDK_HOME` apunta a `C:\Users\manue\Downloads\gbdk-win64\gbdk` en esta máquina.

## Trampas que costaron tiempo

1. **La VRAM se descarta fuera del VBlank.** El primer demo pintaba celda a
   celda con `set_bkg_tile_xy` en mitad del frame: en `gbemu` se veía bien y en
   un emulador exacto salían letras a medias, bloques sueltos y restos del
   título. La solución es el mapa en WRAM + DMA en VBlank, y el test que lo
   vigila.
2. **El marcador salía al revés.** Al pasar los dígitos de división a restas,
   el bucle empezaba por el dígito más significativo y lo colocaba a la derecha:
   168 se veía como `86100`. Ahora la posición es `x + (digits - i)`.
3. **`adc hl, de` no lo ensambla GBDK.** Una suma de 32 bits en `add_score`
   generó esa instrucción y el enlazador falló con "Invalid Addressing Mode",
   sin señalar el archivo. La puntuación es de 16 bits con tope en 65.000.
4. **El parpadeo de línea iba después de comprobar el bloque.** Las filas a
   borrar están llenas (`v != 0`), así que la rama `T_FLASH` nunca se alcanzaba.
   Ahora la condición del flash se evalúa primero.
5. **`png2asset` no emite en orden de lectura.** Agrupa en celdas de 8x16 y
   dentro de cada celda emite la mitad superior y luego la inferior. Con
   `-sw 8 -sh 8` además duplica el número de tiles (96 en vez de 48). La hoja
   se dibuja con `emission_position()` (celda 8x16) y `-tiles_only`.
6. **Las divisiones se comen el frame.** `__moduint`/`__divuint` de SDCC cuestan
   ~8.000 ciclos: los dígitos se calculan por restas con potencias de 10 y
   `unpack()`/`field_mini()` recorren filas y columnas en vez de usar `%` y `/`.
7. **El volcado completo no cabe en un VBlank.** 1.152 B de mapa a ~8-12
   puntos por byte rozan los 4.560 del VBlank; por eso se vuelcan 6 filas por
   frame (de abajo arriba, que es donde está la acción) y el resto espera.

## Qué está verificado

- `verify.py --frames 90`: 16 comprobaciones `[OK]`, `RESULTADO: OK`.
- `tools/test_rules.py`: arranque, borrado de dos líneas (2 líneas, score 324),
  game over al tapar las filas 0-1, y ciclo game over → título → partida nueva
  con récord conservado y tablero vacío.
- `tools/test_vram.py`: 0 escrituras de CPU a VRAM con la LCD encendida y
  pantalla idéntica a la ejecución normal.
- Capturas revisadas: título, partida, pausa, parpadeo de línea, después de
  borrar y game over (`scratch/`).

## Qué NO está verificado

- **Audio**: `gbemu` no emula la APU. Los efectos existen (`sfx.c`) pero no se
  han escuchado aquí.
- **Hardware real**: probado en el emulador incluido y con el bloqueo de VRAM
  simulado; falta un flashcart.
- **Timing fino**: `gbemu` no es ciclo-exacto. El arranque de partida cuesta
  ~2 frames y el borrado de línea congela 1-2 frames.
- **Música**: no hay motor en el SDK.
