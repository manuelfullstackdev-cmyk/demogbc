---
name: gbc-5-entrega
description: Etapa 5 (entrega) del pipeline gbc: verificación final con verify.py, cabecera legal en inspect_rom.py y entrega del .gbc con ruta, tamaño, bancos y checksum. Úsala al cerrar un encargo, al preparar una ROM para hardware real o cuando haya que decidir si algo está terminado.
---

# Etapa 5 — entrega

Cierre del pipeline: la ROM pasa la cadena completa y se entrega con sus datos.
Es determinista, no hay criterio visual aquí (eso fue la etapa 3).

## Comandos

```bash
python gbc/scripts/verify.py <proyecto> --frames 90 --brief     # 15 chequeos
python gbc/scripts/inspect_rom.py <proyecto>/build/<rom>.gbc    # logo, checksums, bancos
python gbc/scripts/gate.py <proyecto> run entrega               # deja build/gates/entrega.log
```

`verify.py` devuelve `0` (todo OK), `1` (fallo duro) o `2` (fallo blando: falta una
herramienta opcional, p. ej. un emulador externo). El log final va a
`build/gates/entrega.log`.

## Qué significa "terminado"

1. `build.py` compila **sin warnings**.
2. `verify.py --frames 90` imprime `RESULTADO: OK` (15 chequeos).
3. `check_gfx.py` valida todos los assets.
4. Hay una captura reciente y **la has mirado**: HUD legible, sprites en su sitio,
   colores del diseño.
5. Ningún banco pasa del 90 % (`build/build_report.json`).
6. No hay temporales ni `__pycache__` en el proyecto.
7. **La ROM existe y la nombras**: `build/<rom>.gbc` compilada en este turno, con
   ruta, tamaño y bancos en la respuesta.
8. La cabecera es de hardware real: `inspect_rom.py` dice `Logo OK` y en `verify.py`
   salen verdes `logo_nintendo`, `checksum_header`, `mbc`, `flag_cgb` y
   `ram_cartucho`.
9. La UI coincide con el estado final (HUD actualizado antes de los overlays).
10. La captura es posterior al dibujado (2–4 frames tras el cambio de estado).

Regla de cierre: **ningún turno que toque código, arte o `project.json` acaba sin
un `.gbc` recién compilado**. Si no compila, se dice el error exacto en vez de
entregar la ROM anterior como nueva. Un encargo solo documental no recompila: basta
con citar el `.gbc` vigente.

## Formato de la respuesta

```
ROM   build/<rom>.gbc  <bytes> B | <N> bancos | checksum 0x<XX>
verify   15/15 OK   (o: falla <chequeo>: <motivo>)
```

Y debajo, en una o dos líneas: qué se cambió, cómo se comprobó y qué queda
pendiente con su motivo.

## Si va a hardware real

- Logo `0x0104`–`0x0133` y checksum `0x014D` válidos (los pone `makebin`; no se
  parchean a mano).
- Modo CGB declarado: `0x80` corre en DMG, `0xC0` no; `cgb: "compat"` si debe correr
  en ambas.
- Cartucho con batería (`mbc5+ram+batt`) si el juego guarda.
- Di explícitamente que `verify.py` **no sustituye** una prueba en consola con
  flashcart.

## Límites conocidos (dilos, no los tapes)

- **Música**: no hay motor en el SDK; hUGEDriver no está probado aquí. Los efectos
  por registros APU (`sfx.c`) sí están verificados.
- **Emulación**: `gbemu` cubre CPU, PPU, MBC y paletas; **no** emula audio y su
  timing es aproximado. `pyboy` no está instalado.
- **Guardado real**: la SRAM se emula dentro de la ejecución; la persistencia entre
  sesiones depende del cartucho.
- **`--max-allocs-per-node`** no se puede pasar desde `lcc`.
- **Pillow** no está en el Python del sistema; usa el Python del runtime de DSH.

## Cómo se acepta

Enseña la salida de `verify` (o el resumen: 15/15 OK), el `inspect_rom` y el bloque
ROM; **para**. `gate.py accept entrega` lo ejecuta el usuario y cierra el pipeline.
