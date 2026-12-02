---
name: gbc-1-arte
description: Etapa 1 (arte) del pipeline gbc: convertir PNG a tiles y metasprites con png2asset, validar colores/celdas/OAM y cuadrar pies con el suelo antes de compilar. Úsala cuando haya que crear o cambiar gráficos, paletas, tilesets, niveles o poses de sprite.
---

# Etapa 1 — arte

Primera etapa del pipeline (`gbc/PIPELINE.md`). Aquí se deja el arte listo y
medido; **no** se toca `src/` ni se compila la ROM: eso es la etapa 2.

## Entradas y salidas

| Entrada | Salida que se acepta |
| --- | --- |
| `gfx/*.png`, `assets.json`, `tools/gen_art.py` o `tools/gen_gfx.py` | `build/gates/arte.log` |

## Reglas del arte (se rompen solas)

- **≤4 colores por tile de 8x8, ≤32 por capa**. `assets.py` los mide leyendo el PNG.
- **Celdas**: `-sw`/`-sh` de `assets.json` deben cuadrar con la rejilla del PNG; un
  sprite que no sea `cols*rows` celdas es sospechoso.
- **Paletas de claro a oscuro**: png2asset numera 0 = color más claro. La paleta CGB
  se declara en ese mismo orden o todo el arte sale invertido.
- **Fondo de los PNG de sprite = su color más claro**: el valor 0 de la paleta de
  objetos es transparencia. Un fondo magenta acaba en el índice 2 y deja un
  rectángulo opaco.
- **Dibuja pegado al borde inferior de la celda**: el pivote del metasprite es
  `alto/2`; si cambias el alto de celda, el héroe se hunde sin que nada falle.
- **≤10 sprites por línea de barrido** (40 en total). Un cuerpo largo se dibuja como
  tiles de fondo, no como sprites.
- Si el código C menciona índices fijos (`T_*`, `*_metasprites[i]`), añade
  `-keep_duplicate_tiles` / `-sprite_no_optimize`, o png2asset deduplicará y
  cambiará los índices.

## Comandos

```bash
# 1. regen del arte procedural (solo si el proyecto lo tiene; Pillow)
python gbc/templates/gbc-game/tools/gen_gfx.py   # o tools/gen_gfx.py del proyecto

# 2. PNG -> .c
python gbc/scripts/assets.py <proyecto> --force

# 3. ¿el .c sigue siendo fiel al PNG?
python gbc/scripts/check_gfx.py <proyecto> --brief

# 4. medida estática: arte viejo, rejilla, metasprites, OAM por celda, pivotes
python gbc/scripts/art_guard.py <proyecto>

# 5. medida de poses: sprites, recorte en bordes, planta vs PLAYER_FEET
python gbc/scripts/frame_report.py <proyecto> --pies <PLAYER_FEET>

# 6. la etapa, con su log
python gbc/scripts/gate.py <proyecto> run arte
```

`gate.py run arte` ejecuta el generador si existe, `assets.py --force`,
`art_guard.py` y `frame_report.py`, y deja el resultado en `build/gates/arte.log`.
Falla si el PNG es más viejo que el generador, si la rejilla no cuadra, si un
metasprite no es `cols*rows`, si una celda pasa de 40 sprites o si la planta no
coincide con `PLAYER_FEET`.

## Diagnóstico rápido

| Síntoma | Causa probable | Arreglo |
| --- | --- | --- |
| `check_gfx`: `tileset 102` con PNG de 112 | deduplicación de png2asset | `-keep_duplicate_tiles` |
| `check_gfx`: `head 160 B` con PNG de 256 B | deduplicación en sprite indexado | `-sprite_no_optimize` |
| El héroe flota o se hunde 4 px | celda más alta → pivote distinto | ajusta `HERO_DRAW_DY` / `PLAYER_FEET` |
| Rectángulo opaco alrededor del sprite | fondo del PNG no es el más claro | repinta el fondo con el color más claro |
| Campo negro y paredes brillantes | paleta invertida | declara `bg_palettes` de claro a oscuro |
| Tiles cambiados al añadir arte | índices fijos desplazados | `-keep_duplicate_tiles` |
| El PNG está bien y el juego no | `.c` viejo | `assets.py --force` y `check_gfx` |

## Cómo se acepta

Enseña `build/gates/arte.log` (o un resumen: tiles por asset, avisos de
`art_guard`/`frame_report`), di qué se ve en las capturas de referencia y **para**.
La aceptación es del usuario: `gate.py accept arte` no lo ejecuta el agente.
Si te rechazan, corriges el arte, repites `run arte` y vuelves a enseñar.
