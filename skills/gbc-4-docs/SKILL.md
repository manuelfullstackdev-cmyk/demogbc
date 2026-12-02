---
name: gbc-4-docs
description: Etapa 4 (docs) del pipeline gbc, la del agente handoff-docs: escribir el NOTES.md que resume ROM, tiles, OAM, offsets WRAM, pipeline y trampas. Úsala cuando haya que documentar un proyecto para que otra sesión siga sin releer el código.
---

# Etapa 4 — docs (handoff)

Escribe el `NOTES.md` que leería otro agente (o tú en tres semanas) sin releer
`src/`. No inventa y no cuenta la historia del desarrollo: copia números de los
logs.

## Entradas

- `build/build_report.json` y `build/gates/*.log`: lo ya medido.
- `scratch/qa-report.json`: veredicto visual y problemas.
- `src/game.h` y `assets.json`: geometría, reparto de OAM, tiles.
- `gbc/reference/`: trampas conocidas.
- Contrato del agente: `gbc/agents/handoff-docs.md`.

## Comando

```bash
python gbc/scripts/gate.py <proyecto> run docs    # deja el encargo en build/gates/docs.prompt.txt
```

## Qué va en `NOTES.md`

1. **Estado**: ROM, tamaño, bancos, checksum, `verify` en verde y la fecha.
2. **Assets**: por PNG, celdas, poses, tiles que ocupa, `TILE_BASE`.
3. **OAM**: reparto por rango y el peor caso medido (sprites por línea).
4. **Geometría**: `PLAYER_FEET`, `HERO_DRAW_DY`, pivotes y **por qué** ese número
   (una línea de motivo).
5. **Pipeline**: `gen_art.py` → `assets.py --force` → `build.py`; `ship.py` y
   `gate.py` como atajos.
6. **Trampas nuevas**: síntoma, causa y arreglo, solo las que costaron tiempo.
7. **Tests/probes** que existen y qué cubren.

## Contrato que comprueba el gate

- Menciona explícitamente `OAM` y `tiles` (el gate busca esas palabras).
- Es más nuevo que el inicio de la etapa.
- Los números salen de los logs, no de memoria.

## Reglas

- Español, frases cortas, sin marketing.
- Si no lo compilaste o ejecutaste, no va.
- Lo pendiente se dice como pendiente, con su motivo.
- No toques `src/`, `assets.json` ni los scripts: esta etapa solo documenta.

## Cómo se acepta

Enseña el `NOTES.md` (o su índice de secciones) y **para**. `gate.py accept docs`
lo ejecuta el usuario.
