# 08 — Flujo de trabajo: de la idea al ROM verificado

## 1. Arrancar un proyecto nuevo

```bash
cp -r templates/gbc-game mi-juego        # o copia la carpeta a mano
cd mi-juego
```

Si el proyecto queda en `<raiz>/snake` (hermano de `gbc/`), el `..\..` de la
plantilla ya no apunta al paquete. Los wrappers prueban `../gbc` antes de
fallar; si el proyecto sale del árbol del SDK, define `GBC_AGENT`. Para los comandos
directos de abajo usa `PKG=../gbc` (o `PKG=..` si el proyecto vive dentro de
`gbc/`).

Edita `project.json` (`name`, `rom`, `title`, `cgb`, `mbc`) y comprueba que compila
antes de tocar nada:

```bash
PKG=../gbc       # proyecto hermano de gbc/; dentro del paquete, PKG=..
python "$PKG/scripts/build.py" .
python "$PKG/scripts/verify.py" . --frames 60
```

Los dos deben terminar en verde. Si no, el problema es del entorno (GBDK, Python) y
no del juego.

## 2. El ciclo normal

```
arte/ideas ─▶ tools/gen_gfx.py ─▶ gfx/*.png ─▶ assets.py ─▶ src/gfx/*.c
                                                   │
                                              check_gfx.py
                                                   │
                                              build.py ─▶ build/*.gbc
                                                   │
                                       verify.py ─▶ emu.py ─▶ captura PNG
```

| Paso | Comando | Señal de que salió bien |
| --- | --- | --- |
| Regenerar el arte | `python tools/gen_gfx.py` | `OK: N tiles -> gfx/*.png + src/gfx/level.c` |
| Convertir | `python "$PKG/scripts/assets.py" .` | `[OK] tileset: 32 tiles` |
| Comparar | `python tools/check_gfx.py` (o `python "$PKG/scripts/check_gfx.py" .`) | `3 [OK]`, exit 0 |
| Compilar | `python "$PKG/scripts/build.py" .` | `ROM ... 32768 B`, barras por banco |
| Verificar | `python "$PKG/scripts/verify.py" . --frames 90 --brief` | `RESULTADO: OK` o solo los fallos |
| Mirar | `python "$PKG/scripts/emu.py" build/x.gbc --frames 90 --screenshot build/shot.png` | `OK True`, captura generada |

En Windows hay atajos: `build.bat`, `build.bat verify`, `build.bat clean`. En
Linux/macOS, `./build.sh` con los mismos modos (no ejecutado en la máquina de
referencia: no hay shell POSIX utilizable —WSL sin distro y Git-Bash bloqueado—;
sí está probado `build.bat`).

## 3. Añadir una mecánica

1. **Define el estado** en `src/game.h` (constantes, límites, índices de tile).
2. **Escribe la lógica** en un módulo nuevo (`src/orbs.c` es el modelo: `init`,
   `tick`, y un par de funciones de consulta). Declara `BANKED` solo si hace falta.
3. **Dibuja** con la función de actualización correspondiente. Recuerda `SPR_X/SPR_Y`
   y no mover más de 10 sprites por línea.
4. **Engancha** en `main.c`: `init` antes del bucle, `tick` dentro del tick de
   lógica.
5. **Suena**: añade la llamada a `sfx_*` en el punto exacto del cambio de estado.
6. **Verifica**: `verify.py --frames N --brief` y una captura. Si la captura no
   muestra el cambio, el bug está en el dibujado, no en la lógica. Para reglas
   (victoria, puerta, depósito), añade un test en `tools/` con `gbemu` y estado del
   `.noi`; imprime una línea por escenario.

## 4. Reglas de oro (aprendidas a base de bugs)

1. **Un solo dueño de VRAM por zona.** El fondo en `0x9000`, los sprites en
   `0x8000`. Nada de GDMA a `0x8000` con el bit 4 de `LCDC` a 0.
2. **Los índices de tile son constantes con nombre** (`T_FLOOR`, `HERO_TILE_BASE`),
   nunca números sueltos.
3. **No bloquees el frame.** Ni `while` de DMA, ni `vsync()` dentro de un efecto, ni
   esperas activas.
4. **La lógica va a 60 Hz efectivos**: con doble velocidad, salta un VBlank de cada
   dos (`half ^= 1`).
5. **Todo cambio de arte termina en `check_gfx.py`.** Es lo que detecta el desfase
   entre PNG y `.c`.
6. **Cada mecánica nueva pasa por `verify.py --frames`.** Un ROM que compila y no
   pinta nada es un fallo, no un avance.
7. **Los warnings de SDCC se leen.** Casi siempre señalan un `implicit declaration`
   que en runtime se convierte en basura.
8. **Documenta lo que comprobaste, no lo que crees.** Si no lo has ejecutado, no
   entra en la referencia.
9. **Los tests van en `tools/`**, no en `build/`: `build.py --clean` borra el
   contenido de `build/`.
10. **Presupuesto de contexto**: un `verify.py` final, una captura revisada y
    `--brief`/`--json` para los pasos intermedios.

## 5. Recetas rápidas

**Añadir un tile de fondo**

1. Añade el nombre al final de `TILE_ORDER` en `tools/gen_gfx.py`.
2. Regenera arte y mapa, reconvierte, recompila.
3. Usa la constante nueva en `level_grid()` o en `main.c`.

**Añadir un sprite**

1. Dibuja el PNG (8x8 o 16x16, 4 colores, fondo = el color más claro: el valor 0
   es transparente).
2. Añade la entrada a `assets.json` con `-sw/-sh/-spr8x8`.
3. `assets.py` y usa `xxx_metasprites[]` con `move_metasprite_ex`.

**Añadir un efecto de sonido**

1. Copia el patrón de `tone()` en `sfx.c`.
2. Dispara desde la lógica, nunca desde el dibujado.
3. Si necesita duración, avanza en `sfx_update()`.

**Cambiar el tamaño del cartucho**

1. `project.json`: `mbc` y `ram_banks`.
2. Si añades `#pragma bank N`, deja `rom_banks` en `auto`.
3. `verify.py` compara cabecera con configuración: si mientes, falla.

## 6. Antes de dar el trabajo por terminado

- [ ] `build.py` sin warnings.
- [ ] `verify.py --frames 90` → `RESULTADO: OK`.
- [ ] `check_gfx.py` → todos los assets en verde.
- [ ] Captura revisada a ojo (HUD legible, sprites en su sitio, colores del diseño).
- [ ] Si la captura es de una transición, se tomó 2–4 frames después del cambio.
- [ ] `build_report.json` con los bancos por debajo del 90 %.
- [ ] Ningún archivo temporal en el proyecto (`build/.tmp`, `*.ihx`, `__pycache__`).
- [ ] Si tocaste el arte, el PNG y el `.c` están sincronizados.
- [ ] `build/<rom>.gbc` recién compilado, y en la respuesta su ruta, tamaño y bancos.
- [ ] `NOTES.md` con ROM, checksum, tiles, OAM, offsets WRAM y tests.
