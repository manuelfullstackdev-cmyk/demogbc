/*
 * hud.c - Mapa de fondo en WRAM y volcado a VRAM por DMA dentro del VBlank.
 *
 * En hardware real la VRAM solo acepta escrituras fuera del modo 3 del PPU; lo
 * que se escribe mientras la PPU dibuja se descarta sin avisar. El primer demo
 * pintaba celda a celda con set_bkg_tile_xy en mitad del frame: en gbemu se
 * veia bien y en un emulador exacto salian letras a medias, bloques sueltos y
 * restos del titulo.
 *
 * Por eso el juego no toca 0x9800 desde la logica: mantiene el mapa completo
 * (tiles y atributos, 32 bytes por fila) en WRAM y lo vuelca en el VBlank unas
 * pocas filas por frame con DMA general, que lo ejecuta el controlador y no la
 * CPU. El buffer usa paso 32 porque es el del mapa de VRAM; las columnas 20-31
 * no se ven (scroll 0).
 */
#include <string.h>

#include "game.h"

#define MAP_STRIDE 32
#define MAP_ROWS 18
#define MAP_BYTES ((uint16_t)MAP_STRIDE * MAP_ROWS)

/* Filas que se vuelcan como maximo por VBlank (12 DMA de 32 B, ~380 B). */
#define ROWS_PER_FLUSH 6

/* Hay filas pendientes de volcar; lo consulta el bucle principal. */
uint8_t hud_dirty = 1;

/* Bits 0..17: filas del mapa que cambiaron desde el ultimo volcado. */
static uint32_t row_pending = 0x3FFFFul;

/* +16 bytes para poder alinear a 16: el DMA ignora los 4 bits bajos del origen. */
static uint8_t tile_raw[MAP_BYTES + 16];
static uint8_t attr_raw[MAP_BYTES + 16];
static uint8_t *map_tile;
static uint8_t *map_attr;

void hud_init(void) {
    map_tile = (uint8_t *)(((uint16_t)tile_raw + 15u) & 0xFFF0u);
    map_attr = (uint8_t *)(((uint16_t)attr_raw + 15u) & 0xFFF0u);
    memset(map_tile, 0, MAP_BYTES);
    memset(map_attr, 0, MAP_BYTES);
    row_pending = 0x3FFFFul;
    hud_dirty = 1;
}

/*
 * DMA general (HDMA5 con el bit 7 a 0): copia en bloque y detiene la CPU hasta
 * terminar. OJO: despues de un DMA general HDMA5 vale 0xFF, y su bit 7
 * significa "transferencia NO activa": esperar por el cuelga el juego. No hay
 * nada que esperar.
 */
static void gdma_copy(uint16_t dst, const uint8_t *src, uint16_t len) {
    HDMA1_REG = (uint8_t)((uint16_t)src >> 8);
    HDMA2_REG = (uint8_t)((uint16_t)src & 0xF0u);
    HDMA3_REG = (uint8_t)(0x80u | ((dst >> 8) & 0x1Fu));
    HDMA4_REG = (uint8_t)(dst & 0xF0u);
    HDMA5_REG = (uint8_t)((len >> 4) - 1u);
}

/*
 * Volcado por filas. Llamar SOLO al principio del VBlank (justo despues de
 * vsync) o con la LCD apagada. Cuatro filas son ocho DMA de 32 B: entra de
 * sobra en los ~4.500 ciclos de la ventana.
 */
void hud_flush(void) {
    uint8_t y;
    uint8_t done = 0;
    uint16_t off;

    /* De abajo arriba: el tablero se llena desde el fondo, asi que las filas
       que el jugador esta mirando (y el parpadeo de linea) salen primero. */
    for (y = MAP_ROWS; y > 0 && done < ROWS_PER_FLUSH; y--) {
        uint8_t row = (uint8_t)(y - 1);

        if (!(row_pending & ((uint32_t)1 << row))) {
            continue;
        }
        row_pending &= (uint32_t)~((uint32_t)1 << row);
        done++;
        off = (uint16_t)row * MAP_STRIDE;
        VBK_REG = VBK_TILES;
        gdma_copy((uint16_t)(0x9800u + off), map_tile + off, MAP_STRIDE);
        VBK_REG = VBK_ATTRIBUTES;
        gdma_copy((uint16_t)(0x9800u + off), map_attr + off, MAP_STRIDE);
    }
    VBK_REG = VBK_TILES;
    hud_dirty = (row_pending != 0ul) ? 1 : 0;
}

void put_tile(uint8_t x, uint8_t y, uint8_t tile, uint8_t pal) {
    uint16_t i;

    if (x >= SCREEN_COLS || y >= SCREEN_ROWS) {
        return;
    }
    i = (uint16_t)y * MAP_STRIDE + x;
    if (map_tile[i] == tile && map_attr[i] == pal) {
        return;
    }
    map_tile[i] = tile;
    map_attr[i] = pal;
    row_pending |= (uint32_t)1 << y;
    hud_dirty = 1;
}

void put_row(uint8_t x, uint8_t y, uint8_t w, const uint8_t *tiles, const uint8_t *attrs) {
    uint8_t i;

    if (y >= SCREEN_ROWS || x >= SCREEN_COLS) {
        return;
    }
    for (i = 0; i < w && (uint8_t)(x + i) < SCREEN_COLS; i++) {
        put_tile((uint8_t)(x + i), y, tiles[i], attrs[i]);
    }
}

/* Borra el mapa logico: la siguiente pasada de dibujo lo rellena entero. */
void screen_forget(void) {
    memset(map_tile, 0, MAP_BYTES);
    memset(map_attr, 0, MAP_BYTES);
    row_pending = 0x3FFFFul;
    hud_dirty = 1;
}

void screen_fill(uint8_t tile, uint8_t pal) {
    uint8_t x, y;

    for (y = 0; y < SCREEN_ROWS; y++) {
        for (x = 0; x < SCREEN_COLS; x++) {
            put_tile(x, y, tile, pal);
        }
    }
}

static uint8_t glyph_tile(char c) {
    if (c >= '0' && c <= '9') {
        return (uint8_t)(T_DIGIT_0 + (uint8_t)(c - '0'));
    }
    if (c >= 'A' && c <= 'Z') {
        return (uint8_t)(T_A + (uint8_t)(c - 'A'));
    }
    return T_CELL;
}

void text_at(uint8_t x, uint8_t y, const char *s, uint8_t pal) {
    while (*s && x < SCREEN_COLS) {
        put_tile(x, y, glyph_tile(*s), pal);
        x++;
        s++;
    }
}

/*
 * Digitos por resta, no por division: __moduint/__divuint de SDCC cuestan
 * ~8.000 ciclos por llamada y el marcador se refresca en cada caida. Con la
 * tabla de potencias de 10 son como mucho 9 restas por digito.
 */
static const uint16_t pow10[5] = {1u, 10u, 100u, 1000u, 10000u};

void number_at(uint8_t x, uint8_t y, uint16_t value, uint8_t digits, uint8_t pal) {
    uint8_t i;
    uint8_t d;

    if (digits > 5) {
        digits = 5;
    }
    for (i = digits; i > 0; i--) {
        uint16_t p = pow10[i - 1];

        d = 0;
        while (value >= p) {
            value = (uint16_t)(value - p);
            d++;
        }
        /* i empieza en el digito MAS significativo: va a la izquierda. */
        put_tile((uint8_t)(x + (digits - i)), y, (uint8_t)(T_DIGIT_0 + d), pal);
    }
}

/* Banda opaca solo sobre el campo: sirve para PAUSE y GAME OVER. */
void field_band(uint8_t y0, uint8_t h) {
    uint8_t x, y;

    for (y = y0; y < (uint8_t)(y0 + h) && y < SCREEN_ROWS; y++) {
        for (x = 0; x < FIELD_W; x++) {
            put_tile(x, y, T_PANEL, 0);
        }
    }
}

void hud_layout(void) {
    uint8_t x, y;

    for (y = 0; y < SCREEN_ROWS; y++) {
        put_tile(PANEL_X, y, T_SEP, 0);
        for (x = (uint8_t)(PANEL_X + 1); x < SCREEN_COLS; x++) {
            put_tile(x, y, T_PANEL, 0);
        }
    }
    text_at(11, 0, "SCORE", 0);
    text_at(11, 3, "LEVEL", 0);
    text_at(11, 6, "LINES", 0);
    text_at(11, 9, "NEXT", 0);
    text_at(11, 15, "HI", 0);
    hud_paint();
}

void hud_paint(void) {
    uint8_t x, y;

    number_at(11, 1, score, 5, 0);
    number_at(11, 4, level, 2, 0);
    number_at(11, 7, (uint16_t)((lines_total > 999u) ? 999u : lines_total), 3, 0);
    number_at(11, 16, best, 5, 0);

    for (y = 10; y < 14; y++) {
        for (x = 12; x < 17; x++) {
            put_tile(x, y, T_PANEL, 0);
        }
    }
    field_mini(field_next(), 13, 10);
}
