# Pipeline con aprobacion humana

Regla unica: **ninguna etapa arranca hasta que el usuario acepte lo que produjo
la anterior**. No es una recomendacion, `gate.py` la impone: `run` de una etapa
con otra previa sin aceptar sale con codigo 2 y no ejecuta nada.

El motivo salio de construir el demo: un agente se equivoco midiendo los pies
del heroe, se compilo encima, y el error se arrastro tres etapas hasta una
captura. Aceptar cada etapa cuesta un minuto; rehacer tres etapas cuesta tokens
y confianza.

## Etapas

| # | Etapa | Tipo | La ejecuta | Artefacto que se acepta |
| - | ----- | ---- | ---------- | ----------------------- |
| 1 | `arte` | determinista | `gate.py` | `build/gates/arte.log` |
| 2 | `build` | determinista | `gate.py` | `build/gates/build.log` + ROM |
| 3 | `qa` | agente `pixel-qa` | el agente | `scratch/qa-report.json` |
| 4 | `docs` | agente `handoff-docs` | el agente | `NOTES.md` |
| 5 | `entrega` | determinista | `gate.py` | `build/gates/entrega.log` |

`art-curator` no es etapa: se consulta dentro de la 1 cuando hay que decidir
arte, y deja `scratch/art-review.md` para que el usuario lo lea al aceptar.

Estado en `<proyecto>/.gates.json` (fuera de `build/`, a proposito: `build.py
--clean` no debe borrar aprobaciones).

## Uso

```bash
python scripts/gate.py mega status                       # donde estamos y que toca
python scripts/gate.py mega run arte                     # ejecuta la etapa 1
python scripts/gate.py mega accept arte --nota "pies ok" # solo el usuario
python scripts/gate.py mega reject arte --nota "pose 5 cortada"
python scripts/gate.py mega reset arte                    # empezar de cero desde ahi
```

Estados: `sin_hacer` -> `pendiente_aceptacion` -> `aceptado` (o `rechazado`, que
vuelve a habilitar `run`). Aceptar una etapa **borra** la aceptacion de las
siguientes: si cambias algo arriba, se vuelve a aceptar hacia abajo.

`ship.py` sigue existiendo para iterar rapido mientras no hay nada que aprobar:
es la misma cadena sin puertas. Cuando llegas a algo presentable, se pasa a
`gate.py`.

## Contrato de cada etapa

- **arte**: `tools/gen_art.py` (si existe) -> `assets.py --force` -> `art_guard.py`
  -> `frame_report.py`. Falla si el PNG es mas viejo que el generador, si la
  rejilla no cuadra con `-sw/-sh`, si los metasprites no son `cols*rows`, si una
  celda pasa de 40 sprites, o si la planta dibujada no coincide con
  `PLAYER_FEET`.
- **build**: `build.py` + `check_gfx.py --brief`. La ROM tiene que existir y ser
  mas nueva que el inicio de la etapa.
- **qa**: el agente mira el juego y escribe `scratch/qa-report.json` con
  `veredicto`, `resumen`, `capturas` y `problemas`. Sin capturas no hay
  aceptacion: un veredicto sin evidencia no vale.
- **docs**: `NOTES.md` con estado, assets/tiles, reparto de OAM, geometria,
  pipeline y trampas. El gate comprueba que menciona `OAM` y `tiles` y que es mas
  nuevo que el inicio de la etapa.
- **entrega**: `verify.py --frames 90 --brief` en verde, con log.

## Que hace el agente al llegar a una etapa de agente

1. `gate.py run <etapa>` deja el encargo en `build/gates/<etapa>.prompt.txt`.
2. El agente lee `agents/<nombre>.md` y produce el artefacto.
3. El agente **para** y pide la aceptacion. No lanza la etapa siguiente ni
   "de paso" arregla cosas de otra etapa.

## Cuando un paso no existe

Si el proyecto no tiene `tools/gen_art.py`, la etapa 1 se salta la generacion y
mide el PNG que haya. No es un fallo: es un proyecto con arte de fuera.
