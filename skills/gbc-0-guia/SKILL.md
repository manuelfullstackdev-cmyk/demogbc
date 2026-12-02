---
name: gbc-0-guia
description: Punto de entrada del paquete gbc para Game Boy Color con GBDK-2020. Ordena el trabajo por etapas (arte, build, qa, docs, entrega), dice qué script usar en cada situación y resume las trampas que rompen un juego. Úsala al empezar cualquier encargo que cree, arregle, optimice o entregue un ROM .gbc.
---

# Guía del paquete `gbc/` — Game Boy Color con GBDK-2020

`gbc/` es el paquete completo: scripts, plantilla jugable, referencia y estos
skills. Los comandos se ejecutan desde la raíz del SDK (la carpeta que contiene
`gbc/`), salvo que el comando ya incluya la ruta del proyecto. Si trabajas desde
otra carpeta, cambia `gbc/` por la ruta absoluta del paquete o exporta `GBC_AGENT`.

| Pieza | Ruta |
| --- | --- |
| Manual del agente | `gbc/AGENT.md` (reglas y criterios de terminado) |
| Pipeline con puertas | `gbc/PIPELINE.md` |
| Scripts | `gbc/scripts/` |
| Plantilla jugable | `gbc/templates/gbc-game/` |
| Referencia técnica | `gbc/reference/00-indice.md` … `08-flujo.md` |
| Agentes con criterio | `gbc/agents/` (`pixel-qa`, `art-curator`, `handoff-docs`) |

## Orden de trabajo: carga un skill por etapa

| # | Etapa | Skill | Artefacto que se acepta |
| - | ----- | ----- | ----------------------- |
| 0 | Guía | `gbc-0-guia` (este) | — |
| 1 | `arte` | `gbc-1-arte` | `build/gates/arte.log` |
| 2 | `build` | `gbc-2-build` | ROM nueva + `build/gates/build.log` |
| 3 | `qa` | `gbc-3-qa` | `scratch/qa-report.json` con capturas |
| 4 | `docs` | `gbc-4-docs` | `NOTES.md` |
| 5 | `entrega` | `gbc-5-entrega` | `build/gates/entrega.log` (verify final) |

`gate.py` impone el orden: una etapa no arranca hasta que el usuario acepte la
anterior con `gate.py accept`. Aceptar **no** es tuyo: ejecutas, mides, enseñas y
te detienes. Los skills de etapa solo se cargan cuando toca esa etapa.

## Qué script usar

| Situación | Acción |
| --- | --- |
| Juego nuevo | Copia `gbc/templates/gbc-game/` y edita `project.json` |
| Cambiar arte | Edita `tools/gen_gfx.py` o los PNG → `assets.py` → `check_gfx.py` |
| No compila | `build.py` y lee el error: casi siempre ruta, tempdir, título o bancos |
| Compila y no se ve | `emu.py --screenshot` y mira la captura; luego `reference/07-errores.md` |
| Va lento o no cabe | `--profile size`, `gbcompress`, `romusage` |
| Añadir sonido | Patrón de `src/sfx.c` (registros APU), nunca bloqueando |
| Probar una regla (victoria, puerta, depósito) | Script en `tools/` con `gbemu`; lee WRAM del `.noi` e imprime una línea |
| Antes de entregar | `verify.py --frames 90 --brief` + `check_vram.py` + captura revisada + ruta del `.gbc` |
| ¿Se corrompe en consola pero en el emulador se ve bien? | `check_vram.py`: la lógica escribe VRAM fuera del VBlank |
| Ciclo completo de un tiro | `ship.py <proyecto>` (arte → assets → art_guard → frames → build → gfx → verify) |
| Entregar por etapas con aprobación | `gate.py <proyecto> run <etapa>` → enseña → **para** hasta `accept` |
| ¿El arte es viejo? ¿La celda no cuadra? | `art_guard.py <proyecto>` |
| ¿Los pies cuadran con el suelo? ¿Se corta una pose? | `frame_report.py <proyecto>` |
| Va a hardware real | `inspect_rom.py <rom>` → `Logo OK` y checksum correcto |

## Comandos

```bash
python gbc/scripts/assets.py <proyecto>                 # PNG -> .c (solo si cambió)
python gbc/scripts/check_gfx.py <proyecto> [--brief]    # .c == PNG, byte a byte
python gbc/scripts/check_vram.py <proyecto>              # VRAM solo en VBlank
python gbc/scripts/build.py <proyecto> [--clean]        # lcc -> build/<rom>
python gbc/scripts/verify.py <proyecto> --frames 90 --brief
python gbc/scripts/emu.py <rom> --frames 90 --screenshot build/shot.png
python gbc/scripts/inspect_rom.py <rom>                 # cabecera, checksums, bancos
python gbc/scripts/art_guard.py <proyecto>
python gbc/scripts/frame_report.py <proyecto>
python gbc/scripts/ship.py <proyecto>                   # ciclo entero, para en el primer fallo
python gbc/scripts/gate.py <proyecto> status
```

Dentro de un proyecto copiado de la plantilla hay atajos sin Python explícito:
`build.bat` / `./build.sh [verify|clean]` y `python tools/check_gfx.py`, que
localizan el paquete solos (o vía `GBC_AGENT_HOME`).

## Las siete trampas que hay que recordar

1. **`HDMA5F_BUSY` significa "no activa".** Esperar ese bit tras un GDMA cuelga el
   juego. No hay nada que esperar.
2. **OAM está desplazada**: `SPR_X(x)=x+8`, `SPR_Y(y)=y+16`. GBDK no lo corrige.
3. **El fondo va a `0x9000`** cuando `LCDC` bit 4 = 0. Un GDMA a `0x8000` deja la
   pantalla negra.
4. **La VRAM no se escribe desde la lógica.** En modo 3 el PPU descarta la
   escritura sin avisar y `gbemu` no lo modela: el juego se ve perfecto en el
   emulador y sale con letras a medias en consola. Mapa en WRAM, volcado en el
   VBlank por filas, y `check_vram.py` antes de entregar.
5. **png2asset no emite en orden de lectura**: agrupa celdas de `sw`x`sh` (8x16 por
   defecto). Si los índices importan, dibuja en la posición que toca o genera el mapa
   en Python. No uses `-sw 8 -sh 8` con `-tiles_only`: duplica los tiles (48 → 96).
6. **El índice de paleta sigue la luminancia**: png2asset asigna 0 al color más
   claro del PNG y 3 al más oscuro. Declara las paletas de claro a oscuro y, en
   sprites, usa como fondo el color más claro (el valor 0 es transparente).
7. **`png2asset` deduplica tiles y cambia los índices.** Si el código usa índices
   fijos (`T_*`, `head_metasprites`), pasa `-keep_duplicate_tiles` al tileset y
   `-sprite_no_optimize` al sprite indexado a mano. Síntoma: `check_gfx` dice
   `tileset 102` cuando el PNG tiene 112, o `head 160 B` cuando el PNG da 256 B.

## Presupuesto de contexto

- Una tarea normal: **un** `verify.py` final y **una** captura revisada. Los pasos
  intermedios se comprueban con aserciones concretas.
- `--brief`/`--json` para no volcar 15 líneas de `[OK]`; los logs largos van a
  `build/*.log` y solo se lee el final si falla.
- Lee `.h`, `.noi` y `build_report.json` antes que los `.c` generados.
- Los tests viven en `tools/`, no en `build/`: `--clean` borra `build/`.

## Reglas

- Nada se da por bueno sin `verify.py` en verde y una captura mirada.
- Si tocaste código, arte o `project.json`, el turno acaba con un `.gbc` recién
  compilado en `build/` y su ruta, tamaño y bancos en la respuesta.
- La cabecera no se toca a mano: título, CGB, MBC y RAM van en `project.json` y
  `makebin` recalcula logo y `0x014D`.
- Cambia una causa cada vez y vuelve a verificar.
- Si una transición cambia contadores y luego dibuja un overlay, actualiza el HUD
  antes de tapar la pantalla; captura 2–4 frames después del cambio de estado.
- Si tocas arte, PNG y `.c` deben quedar sincronizados (`check_gfx.py`).
- Documenta cada trampa nueva en `gbc/reference/07-errores.md`.
- Responde en español, con comandos y resultados reales.
