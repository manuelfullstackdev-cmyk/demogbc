---
name: gbc-3-qa
description: Etapa 3 (qa) del pipeline gbc, la del agente pixel-qa: mirar el juego en el emulador, capturar poses y escribir scratch/qa-report.json con veredicto y problemas. Úsala cuando haya que revisar cómo se ve el juego, validar alineación/colores/HUD o diagnosticar un fallo visual con evidencia.
---

# Etapa 3 — qa (visual)

La única etapa que dice "esto se ve bien". Sin `scratch/qa-report.json` con
capturas que existan, `gate.py accept qa` no deja pasar. Es la etapa más cara: se
lanza **una vez por entrega**, no por cambio pequeño.

## Entradas

- `build/<rom>.gbc` recién compilada (si es vieja, para: hay que rehacer build).
- `build/gates/arte.log` y `build/gates/build.log`: lo ya medido.
- `gbc/agents/pixel-qa.md`: el contrato del agente.
- `gbc/reference/03-graficos.md` y `07-errores.md` para saber cómo debería verse.

## Cómo se hace

```bash
# estado de hardware en una línea (no llena el contexto)
python gbc/scripts/verify.py <proyecto> --frames 90 --brief

# ¿se escribe VRAM fuera del VBlank? (lo que gbemu no ve)
python gbc/scripts/check_vram.py <proyecto>

# capturas: avanza frames y guarda PNG
python gbc/scripts/emu.py <proyecto>/build/<rom>.gbc --frames 90 --screenshot scratch/qa/01-idle.png

# el encargo de la etapa, que el agente rellena
python gbc/scripts/gate.py <proyecto> run qa
```

El script deja el encargo en `build/gates/qa.prompt.txt`. Las capturas que se
enseñan van numeradas en `scratch/qa/`.

## Qué mirar (lo que no ven los tests)

1. **Sprites**: alineados con el suelo, sin recortes en los bordes, sin parpadeo.
2. **HUD**: legible, con el marcador actualizado **antes** de los overlays. Si hay
   números, comprueba además que el valor es el correcto: fija uno conocido
   (`score = 168`), fuerza el refresco y compara los tiles
   (`gb.bg_tile(11, 1)`); "se ve un número" no descarta un marcador invertido.
3. **Colores**: los del diseño, no invertidos; fondos de sprite transparentes.
4. **Transiciones**: sin restos del frame anterior; captura 2–4 frames después del
   cambio de estado (el frame exacto puede ser anterior al `*_draw()`). Si el
   juego apaga la LCD para cambiar de pantalla, espera a `gb.io[0x40] & 0x80`
   antes de capturar: con la LCD apagada `run_frames` no avanza.
5. **Tiles**: mapa coherente, sin huecos ni tiles cambiados.
6. **Estados límite**: game over, pausa, victoria, puerta, guardado.
7. **VRAM**: `check_vram.py` en verde. Si falla, la pantalla se corrompe en
   consola aunque en `gbemu` se vea perfecta; se arregla en la etapa 2 (mapa en
   WRAM + volcado en VBlank), no aquí.

Mide antes de opinar: `frame_report.py` ya responde por cero tokens si los pies
cuadran con `PLAYER_FEET` y si una pose se corta. Un recorte ajustado sin la línea
de suelo visible **no** valida la alineación.

## Salida obligatoria

`scratch/qa-report.json`:

```json
{
  "veredicto": "ok",
  "resumen": "2-4 lineas en espanol: que probe y que vi",
  "capturas": ["scratch/qa/01-idle.png", "scratch/qa/02-salto.png"],
  "problemas": [
    {"que": "los pies se hunden 4 px", "donde": "pose idle, frame 0", "arreglo": "subir HERO_DRAW_DY"}
  ]
}
```

- `veredicto: "fallo"` si hay cualquier problema visible: la etapa se rechaza y se
  corrige donde toca (arte o código), no aquí.
- `capturas` no puede ir vacía y cada ruta tiene que existir.
- Cada problema lleva **arreglo propuesto**, no solo el síntoma.

## Reglas

- No editas `src/` ni el arte: diagnosticas con evidencia.
- Nada de "parece correcto": o hay captura, o no se afirma.
- Si el problema es de arte, se arregla en la etapa 1 y se repite el pipeline desde
  ahí (aceptar de nuevo las siguientes queda invalidado).

## Cómo se acepta

Enseña las capturas y el `resumen` del reporte, y **para**. `gate.py accept qa` lo
ejecuta el usuario. Si rechaza, se corrige y se repite `run qa`.
