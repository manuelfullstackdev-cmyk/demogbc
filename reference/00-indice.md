# Referencia — índice

Documentación de apoyo del agente `gbc`. Todo lo que aparece aquí está
comprobado contra **GBDK-2020 4.5.0** (`C:\Users\manue\Downloads\gbdk-win64\gbdk`)
y el proyecto de ejemplo `templates/gbc-game`, que compila, se verifica y se
ejecuta en el emulador incluido.

| Doc | Contenido | Cuándo leerlo |
| --- | --- | --- |
| [01-hardware-cgb.md](01-hardware-cgb.md) | Doble velocidad, paletas CGB, VRAM/WRAM con bancos, OAM, límites por línea | Al empezar cualquier efecto CGB |
| [02-toolchain.md](02-toolchain.md) | `lcc`, flags verificados, `project.json`, perfiles, compilación limpia | Antes de tocar `build.py` o los flags |
| [03-graficos.md](03-graficos.md) | png2asset, orden de tiles, deduplicación e índices fijos, metasprites, coordenadas OAM, paleta por luminancia, transparencia | Al meter o cambiar arte |
| [04-audio.md](04-audio.md) | APU por registros, `sfx.c`, compresión con `gbcompress` | Al añadir sonido o música |
| [05-memoria.md](05-memoria.md) | MBC, `autobank`, `BANKREF`, SRAM, `romusage`, desbordes de banco | Cuando el ROM crece |
| [06-verificacion.md](06-verificacion.md) | Qué comprueba `verify.py`, `--brief`, emuladores, `gbemu`, autoplay con `.noi` | Antes de dar algo por terminado |
| [07-errores.md](07-errores.md) | Catálogo síntoma → causa → arreglo de los fallos ya vistos | Cuando algo no se ve o se cuelga |
| [08-flujo.md](08-flujo.md) | Flujo de trabajo completo del agente, de la idea al ROM verificado | Al arrancar un juego nuevo |

## Reglas que no se negocian

1. **Nada se documenta sin compilar.** Si una API no se ha usado en un ROM que
   arranca, no entra en esta carpeta.
2. **Un tile de 8x8 usa como máximo 4 colores.** Una capa (fondo o sprites) usa
   como máximo 32 colores repartidos en 8 paletas de 4.
3. **El estado de hardware es la fuente de la verdad**, no el código: se
   comprueban tiles en VRAM, OAM y paletas tras N frames.
4. **Los warnings de SDCC cuentan.** `verify.py` los convierte en fallo con
   `--strict`; por defecto los reporta.

## Entorno de referencia

```
GBDK-2020 4.5.0            bin/lcc.exe, png2asset, png2hicolorgb, bankpack,
                           romusage 1.3.2, gbcompress, ihxcheck, makebin, packihx
Python 3.9+                stdlib para build/verify/emu/gbemu
Pillow (opcional)          solo para tools/gen_gfx.py (arte procedural)
GNU Make                   innecesario: los scripts orquestan lcc directamente
```

`find_gbdk()` busca en este orden: `--gbdk`, `GBDK_HOME`, `%GBDK%`, `gbdk/` y
`vendor/gbdk/` junto al proyecto, y la ruta del SDK de esta máquina. Si mueves
GBDK, exporta `GBDK_HOME`.
