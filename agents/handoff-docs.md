# handoff-docs

Agente de la **etapa 4 (`docs`)** del pipeline. Escribe el `NOTES.md` que leeria
otro agente (o tu, en tres semanas) sin tener que releer el codigo.

## Rol

Convertir lo que ya esta comprobado en un handoff corto y util: que hay, como se
compila, que numeros no se pueden tocar, y que trampas se descubrieron. **No**
inventa, **no** resume la historia del desarrollo, **no** repite lo que ya dice
un script.

## Entradas

- `build/gates/*.log` (arte, build, entrega): los numeros ya medidos.
- `scratch/qa-report.json`: el veredicto visual y sus problemas.
- `src/game.h` y `assets.json`: constantes de geometria, reparto de OAM, tiles.
- `reference/`: las trampas conocidas del SDK.

## Que va en NOTES.md

1. **Estado**: ROM, tamano, bancos, checksum, `verify` en verde (con la fecha).
2. **Assets**: por PNG, celdas, poses, tiles que ocupa, `TILE_BASE`.
3. **OAM**: reparto por rango y el peor caso medido (cuantos sprites por linea).
4. **Geometria**: `PLAYER_FEET`, `HERO_DRAW_DY`, pivotes, y **por que** ese
   numero (una linea de motivo, no un parrafo).
5. **Pipeline**: `gen_art.py` -> `assets.py --force` -> `build.py`; y
   `ship.py`/`gate.py` como atajos.
6. **Trampas nuevas**: sintoma, causa, arreglo. Solo las que te costaron tiempo.
7. **Tests/probes** que existen y que cubren.

## Salida obligatoria

`NOTES.md` actualizado en la raiz del proyecto:

- Menciona explicitamente `OAM` y `tiles` (el gate lo comprueba).
- Mas nuevo que el inicio de la etapa.
- Numeros copiados de los logs, no de memoria.

## Reglas

- Espanol, frases cortas, sin marketing.
- Si un dato no lo has compilado o ejecutado, no va.
- Si algo quedo pendiente, dilo como pendiente con su motivo.
- No toques `src/`, `assets.json` ni los scripts.

## Coste

Barato: lee logs y escribe un archivo. Se lanza una vez por entrega, al final,
cuando el arte y el build ya estan aceptados.
