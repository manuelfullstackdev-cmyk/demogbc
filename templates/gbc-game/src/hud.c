/*
 * hud.c - Texto de 8x8 con un set reducido de glifos (los del tileset).
 *
 * Escribir una fila completa de tiles de golpe (set_bkg_tiles con h=1) es mas
 * barato que llamar a set_bkg_tile_xy por caracter.
 */
#include "game.h"

/* A-Z -> tile; 0xFF = glifo no incluido en el tileset. */
static const uint8_t font_tiles[26] = {
    T_A,  T_B,  T_C,  0xFF, T_E,  0xFF, T_G,  T_H,  T_I,
    0xFF, 0xFF, 0xFF, T_M,  T_N,  T_O,  T_P,  0xFF, T_R,
    T_S,  T_T,  0xFF, T_V,  T_W,  0xFF, 0xFF, 0xFF,
};

static uint16_t shown_score = 0xFFFFu;
static uint8_t shown_time = 0xFFu;

static uint8_t char_tile(char c) {
    if (c >= '0' && c <= '9') {
        return (uint8_t)(T_DIGIT_0 + (c - '0'));
    }
    if (c >= 'A' && c <= 'Z') {
        uint8_t tile = font_tiles[c - 'A'];
        return (tile == 0xFF) ? T_FLOOR : tile;
    }
    return T_FLOOR; /* espacio y desconocidos */
}

void draw_text(uint8_t x, uint8_t y, const char *s) {
    uint8_t buf[20];
    uint8_t n = 0;

    while (s[n] && (uint8_t)(x + n) < 20u) {
        buf[n] = char_tile(s[n]);
        n++;
    }
    if (n) {
        set_bkg_tiles(x, y, n, 1, buf);
    }
}

void draw_number(uint8_t x, uint8_t y, uint16_t value, uint8_t digits) {
    uint8_t buf[5];
    uint8_t i;

    if (digits > 5) {
        digits = 5;
    }
    for (i = digits; i > 0; i--) {
        buf[i - 1] = (uint8_t)(T_DIGIT_0 + (value % 10u));
        value = (uint16_t)(value / 10u);
    }
    set_bkg_tiles(x, y, digits, 1, buf);
}

void hud_draw_labels(void) {
    draw_text(0, 0, "SCORE");
    draw_text(11, 0, "TIME");
}

void hud_invalidate(void) {
    shown_score = 0xFFFFu;
    shown_time = 0xFFu;
}

/* Solo toca VRAM cuando el valor cambia: cero escrituras en frames normales. */
void hud_update(void) {
    if (score != shown_score) {
        draw_number(6, 0, score, 4);
        shown_score = score;
    }
    if (time_left != shown_time) {
        draw_number(16, 0, time_left, 2);
        shown_time = time_left;
    }
}
