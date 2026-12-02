# 07 — Catálogo de errores reales (con su arreglo)

Todos estos fallos ocurrieron en este proyecto y están resueltos. Sirven como
diagnóstico rápido: busca el síntoma, no la causa.

## Pantalla y color

**En `gbemu` se ve bien; en consola (o en un emulador exacto) salen letras a medias, bloques sueltos y restos de la pantalla anterior**
La lógica escribe VRAM (`set_bkg_tile_xy`, `set_bkg_tiles`, `*ptr = valor` en
`0x9800`) en mitad del frame. La PPU solo acepta escrituras en VBlank y modo 0;
en modo 3 se descartan sin error, así que unas celdas se pintan y otras no.
`gbemu` no modela ese bloqueo y por eso no lo ve. Arreglo: mantener el mapa en
WRAM y volcarlo en el VBlank (por filas y con presupuesto, o con GDMA), y
comprobarlo con `python scripts/check_vram.py <proyecto>`: ejecuta el ROM con el
bloqueo simulado y compara la pantalla. Señal de alarma: `escrituras_ilegales`
distinto de 0 aunque la pantalla coincida (parpadeos invisibles en el emulador).

**El marcador sale invertido (168 se ve como `86100`)**
Al calcular los dígitos por restas en vez de divisiones, el bucle empieza por el
dígito más significativo; si lo colocas en `x + i - 1` sale al revés. La posición
correcta es `x + (digits - i)`. Comprueba el HUD con un valor conocido
(`gb.bg_tile(11, 1)` tras fijar `score = 168`) y no solo "que se vea un número".

**La pantalla se queda negra, el ROM arranca y no se cuelga**
El fondo se copió a `0x8000` por GDMA mientras `LCDC` tiene el bit 4 a 0, así que la
PPU lee los tiles en `0x9000` y encuentra ceros. Copia a `0x9000` (o pon el bit 4
antes). Comprueba con `gb.vram[0][0x1000]`.

**Todo el arte sale con los colores cambiados**
La paleta está en orden oscuro→claro y png2asset numera por luminancia. Declara
`bg_palettes` de claro a oscuro (el índice 0 es el color más claro). Ver
`03-graficos.md` §3.

**El campo se ve negro y las paredes brillantes**
Mismo bug que el anterior, visto desde el otro lado.

**El juego se cuelga en el primer frame, sin animación**
`.noi`/traza muestran el PC atrapado en un bucle junto a `HDMA5`. Es el
`while (HDMA5_REG & HDMA5F_BUSY);` tras un GDMA: ese bit significa "no activa" y
`HDMA5` se lee `0xFF`. Quita la espera; el GDMA ya detiene la CPU.

**Colores incorrectos solo en los sprites**
La entrada 0 de la paleta de sprite es transparente y el PNG tiene como fondo un
color con luminancia media (magenta, por ejemplo), así que ese fondo cae en el
valor 2 y el sprite sale como un rectángulo opaco. Pon como fondo del PNG el color
más claro. Ver `03-graficos.md` §3.

**Los tiles salen desplazados unos píxeles (mitad de un tile)**
El DMA general **ignora los 4 bits bajos** de origen y destino: si el array de
tiles no está alineado a 16 bytes, la copia empieza unos bytes antes y todo el
gráfico se corta a la mitad. png2asset no garantiza alineación. Copia con
`memcpy` cuando `((uint16_t)src | dest | len) & 0x0F` no sea cero, o alinea los
arrays. Síntoma típico: un sprite de 16x16 se ve en cuatro trozos separados.

**La pantalla se ve bien pero el emulador dice "1 color"**
`LCDC` con el bit 7 a 0: nadie llamó a `SHOW_BKG`/`SHOW_SPRITES` o se escribió
`LCDC_REG` a mano sin `LCDCF_ON`.

## Sprites

**Los sprites aparecen 8 px a la izquierda y 16 arriba**
GBDK no aplica el sesgo de OAM. Usa `SPR_X(x) = x+8`, `SPR_Y(y) = y+16`.

**Un sprite de 16x16 sale partido o descentrado**
El metasprite tiene el pivote centrado (`METASPR_ITEM(-8,-8,...)`); si le pasas las
coordenadas de la esquina en vez del centro, se desplaza medio sprite. Pasa el
centro lógico y deja que el metasprite reparta.

**Los sprites parpadean**
Más de 10 sprites en la misma línea de barrido. Reparte verticalmente, reutiliza
OAM para lo que no se ve, o reduce el tamaño.

**Los sprites usan los tiles del fondo**
Ambos viven en `0x8000`-`0x8FFF`. Reserva índices distintos para fondo y sprites
(el proyecto pone el fondo en `0x9000` y los sprites en `0x8000`).

**La pose sale distinta al voltearla (`move_metasprite_flipx`)**
`png2asset` reutiliza tiles volteados por defecto: mete `S_FLIPX`/`S_FLIPY` dentro
de `METASPR_ITEM` ("este bloque es el mismo de antes pero girado"). Al dibujar el
metasprite en espejo, `move_metasprite_flipx` invierte el bit de volteo de OAM y
esos items ya plegados se descolocan: la mitad derecha del sprite aparece 5 px
desplazada y la comparación contra el PNG da 14-20 px de diferencia solo en espejo.
Arreglo: generar el metasprite con `-noflip` (cuesta unos tiles más, ~+6 %). En el
proyecto WLSI se veía como `anda 0`/`anda 1` con 14/512 px de diferencia y un
`aterriza 1` con 12 px que aguantaba cualquier retoque de arte.

## Tiles y arte

**Los tiles del mapa salen con glifos de otro sitio ("5" en vez de suelo)**
Es el desajuste entre el orden de emisión de `-tiles_only` y la numeración de
`-map -source_tileset`. Solución aplicada: generar el mapa en Python con los índices
del array (`write_level_c()`) y no usar `-map`.

**Tras regenerar el arte, los índices `T_*` apuntan a otros tiles**
`png2asset` deduplica tiles por defecto y compacta el array. Si el código usa
índices fijos, todo lo que va después del primer duplicado se desplaza; en OFRENDA
SNAKE el tileset pasó de 112 a 102 tiles y los glifos salieron cambiados. Añade
`-keep_duplicate_tiles` al tileset y `-sprite_no_optimize` al sprite que indexas a
mano, y vuelve a ejecutar `assets.py`. Señal inequívoca: `check_gfx.py` dice
`tileset 102` con un PNG de 112, o `head 160 B` cuando el PNG da 256 B. Ver
`03-graficos.md` §2.

**El HUD muestra basura**
Mismo problema, o falta el tile del dígito en el índice esperado. Comprueba con
`check_gfx.py` y con `gb.bg_tile(x, y)` en el emulador.

**`png2asset -tiles_only -sw 8 -sh 8` genera 64 tiles con cola de basura**
Ese modo no trocea como se espera. Deja el tamaño de celda por defecto o usa
`-spr8x8` para sprites.

**`-spr8x8` y `_TILE_W`/`_TILE_H` no coinciden con la celda**
Esas macros reportan el tile emitido (8x8), no el tamaño de celda. Para saber el
tamaño real, lee `-sw`/`-sh` del manifiesto (`cell_size()` en `check_gfx.py`).

**`check_gfx.py` falla en un asset con `-map` o `-bpp`**
Esos modos cambian el orden y el formato; la comparación byte a byte no aplica. El
script ya los omite (`[nota] sin comparar (modo -map/-bpp)`).

## HUD y estado

**El HUD dice `OF 23/24` pero el panel de victoria dice `24 PANES`**
La transición incrementó el contador y dibujó el overlay sin llamar a `hud_update()`.
Actualiza el HUD **antes** de tapar la pantalla; el overlay debe leer el estado final,
no el valor cacheado del frame anterior.

**La captura muestra el estado anterior justo después de una transición**
El cambio de variable ocurre antes que el `*_draw()` del mismo frame. Avanza 2–4
frames después de detectar `door_state == 2`, la victoria o el depósito, y captura
entonces. En `test_door.py` el primer `door_open.png` salió sin portal por esto.

## Compilación y enlace

**`hud.asm:725: Error: <a> Invalid Addressing Mode` y el mensaje no dice qué archivo es**
Una operación de 32 bits (`uint32_t total = (uint32_t)score + points;`) hace que
SDCC emita `adc hl, de`, que el ensamblador de GBDK no acepta; el error solo
nombra el `.asm` temporal. Deja la aritmética en 16 bits con un tope explícito
(`if (score > (uint16_t)(65000u - points))`) o elimina el intermedio `uint32_t`.
Si de verdad hacen falta 32 bits, súmalos en dos pasos de 16 a mano.

**`lcc: can't find '.rel'`**
No existe el directorio de salida. Créalo (`build/`) o compila con `build.py`, que
lo crea siempre.

**`error 257: Failed to open output file '...lccNNN.asm' (Permission denied)`**
El temporal del sistema no es escribible (sandbox). Pasa `-tempdir=build/.tmp`.

**`sdcc error 194: Bad integer argument`**
`--max-allocs-per-node` no se puede pasar a través de `lcc`. No está disponible; usa
los perfiles `speed`/`size`.

**`error: can't open <TITULO>`**
El título tiene espacios y `lcc` lo parte en dos argumentos. `project.json` lo
sanea a alfanuméricos (máx. 11), pero no pongas espacios a mano.

**`error: ROM is too large for number of banks specified`**
Un `#pragma bank N` pide más bancos de los declarados. Usa `"rom_banks": "auto"`
(`-Wm-yoA`) o sube el número.

**Después de `build.py --clean` desaparecen los tests**
`--clean` borra el contenido de `build/`; si guardaste `test_win.py` ahí, se pierde.
Los tests reutilizables van en `tools/`, no en `build/`.

**`NativeCommandError` en PowerShell al llamar a las herramientas**
Las herramientas escriben en stderr (incluso la ayuda) y PowerShell 7 lo trata como
error. Usa `cmd /c "... 2>&1"` o `2>&1 |`, o llama a los scripts de Python.

**`No se puede crear el tipo` / `[IO.File]::WriteAllBytes` falla**
Sesión de PowerShell en *ConstrainedLanguage*. Usa cmdlets (`Set-Content`,
`[byte[]]`, `New-Item`) o deja que Python escriba los archivos.

## Rendimiento

**El juego va a tirones, la pieza se mueve a saltos o se pierden pulsaciones**
Casi siempre es coste por celda: `array[i]` con índice de 16 bits sale a
~400-800 ciclos en SDCC y `%`/`/` de 16 bits a ~8.000. Repintar 180 celdas por
frame son dos frames enteros. Mide con `DIV_REG` antes y después de la función
(16 kHz: 1 tick = 256 ciclos) y reparte el trabajo: mapa en WRAM, volcado en
VBlank por filas con presupuesto, dígitos por restas con potencias de 10, formas
desempaquetadas con bucles `r`/`c` en vez de `i % n`, y como mucho ~90
`put_tile()` por frame.

## Verificación y emulador

**Durante una transición se pierde una pulsación en los tests**
Un tick puede durar varios frames (repintar el campo, cargar el HUD). Un
`press(..., 3)` entero cae dentro de ese tick y no lo ve nadie: parece que el
juego "no responde". Los tests deben esperar al estado (`wait_state(1)`), dejar
asentar la transición (30-60 frames) y pulsar 8-10 frames.

**`run_frames(1)` no avanza cuando el juego apaga la LCD**
Con la LCD apagada el contador de frames del emulador se congela, así que
`gb.frames` no cambia y el bucle espera indefinidamente. Es normal si el juego
hace `DISPLAY_OFF` para un cambio de pantalla atómico: espera a que
`gb.io[0x40] & 0x80` vuelva a estar encendido antes de capturar.

**El HUD muestra un número, pero es el equivocado**
No basta con "se ve un número": fija un valor conocido (`score = 168`), fuerza
el refresco y compara los tiles de la fila (`gb.bg_tile(11, 1)`), no la captura a
ojo. Así se cazó un marcador invertido (`86100` en vez de `00168`).

**`verify.py --clean` no reconocía la opción**
Se añadió; si ves el error, estás ejecutando una copia vieja del script.

**`romusage: invalid option -J`**
El modo JSON es `-sJ`. `-Q` silencia.

**`ihxcheck` no encuentra el archivo**
Necesita el `.ihx`, no el `.gbc`.

**`emu.py` dice `pyboy no instalado` y sale con 2**
Es un fallo blando: sin PyPI no se puede instalar aquí. Usa `--backend gbemu` o deja
que `auto` caiga en él.

**Una aserción del emulador falla en el frame 10 y pasa en el 40**
El juego escribe el mapa tras cargar tiles y atributos. Sube los frames antes de
culpar al código.

**`gbemu` no encuentra `snake_x`, `body_x` o `door_state`**
Solo los símbolos globales están en el `.noi`; los arrays `static` no. No muevas la
serpiente escribiendo `snake_x`/`snake_y` si el cuerpo es `static`: usa el estado
público (`delivered`, `door_state`) para forzar escenarios y deja que la lógica mueva
el cuerpo. El `.noi` se genera junto al ROM; busca en él las líneas `DEF` con
dirección `0xC0xx`.

**`TypeError: unhashable type: 'list'` al contar colores**
`gb.render()` devuelve listas `[r,g,b]`; conviértelas a tuplas antes de meterlas en un
`set`.

## Audio

**No suena nada**
`NR52` bit 7 a 0 (APU apagada), `NR12` a 0 (volumen 0) o falta el trigger en `NR14`
bit 7. Comprueba los tres en ese orden.

**Suena pero el juego se congela mientras dura el efecto**
El efecto llama a `vsync()` o hace un bucle de espera. Los efectos deben escribir
registros y volver; el avance va en `sfx_update()`.

**La frecuencia está mal**
`f = 131072 / (2048 - x)`, con `x` de 11 bits. Un valor fuera de rango deja el canal
mudo.

## Hardware real

**En el emulador arranca, en la consola se queda en el logo de Nintendo**
La boot ROM valida el logo de `0x0104`-`0x0133` y el checksum de `0x014D` antes de
ejecutar nada. Si parcheaste la cabecera (título, byte CGB, tipo de cartucho) sin
recalcular ese checksum, el logo baja en bucle y no arranca. Recompila con
`build.py` (lo pone `makebin`) o recalcula `0x014D` sobre `0x0134`-`0x014C`.
Comprueba con `verify.py`: `logo_nintendo` y `checksum_header` deben salir `[OK]`.
Ver `01-hardware-cgb.md` §9.

**En la consola se ve todo en gris y `cpu_fast()` no hace nada**
El byte `0x0143` es `0x00` (falta `-Wm-yc`/`-Wm-yC`): la consola arranca en modo
compatible DMG, sin paletas CGB y sin doble velocidad (`KEY1` solo responde en
modo CGB). Pon `"cgb": "compat"` en `project.json` (→ `0x80`, color en CGB y
grises en DMG) o `"cgb": "only"` (→ `0xC0`, ya no arranca en DMG).
