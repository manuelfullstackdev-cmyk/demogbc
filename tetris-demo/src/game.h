/*
 * game.h - Constantes de pantalla, contrato entre modulos y estado global.
 *
 * Reparto de la pantalla (20x18 tiles de 8x8):
 *   - columnas 0-9  : campo de juego, 10x18 celdas de 8x8 (80x144 px)
 *   - columna 10    : separador
 *   - columnas 11-19: panel de puntuacion, nivel, lineas y "next"
 *
 * Todo el juego vive en la capa de fondo: cada celda del campo es un tile con
 * la paleta CGB de su pieza. No se usan sprites, asi que el limite de 10
 * sprites por linea no existe aqui.
 */
#ifndef GAME_H
#define GAME_H

#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>

#include "gfx/tileset.h"

/* --- geometria ----------------------------------------------------------- */
#define SCREEN_COLS 20
#define SCREEN_ROWS 18

#define FIELD_W 10
#define FIELD_H 18
#define FIELD_X 0
#define FIELD_Y 0
#define PANEL_X 10

/* --- indices de tile (orden de tools/gen_tiles.py) --------------------- */
#define T_CELL 0
#define T_BLOCK 1
#define T_GHOST 2
#define T_FLASH 3
#define T_SEP 4
#define T_PANEL 5
#define T_DIGIT_0 6
#define T_A 16

/* --- piezas: el identificador 1..7 ES el indice de paleta CGB ---------- */
#define PIECE_NONE 0
#define P_I 1
#define P_O 2
#define P_T 3
#define P_S 4
#define P_Z 5
#define P_J 6
#define P_L 7

typedef enum {
    ST_TITLE,
    ST_PLAY,
    ST_PAUSE,
    ST_CLEAR,
    ST_OVER
} game_state_t;

extern game_state_t game_state;
extern uint16_t score;
extern uint16_t best;
extern uint16_t lines_total;
extern uint8_t level;

/* Banderas de repintado: el bucle solo vuelca a VRAM cuando algo cambio. */
extern uint8_t field_dirty;
extern uint8_t score_dirty;
extern uint8_t hud_dirty;

uint8_t rnd8(void);


/* --- main.c ------------------------------------------------------------- */
void game_start(void);
void game_over(void);

/* --- field.c ------------------------------------------------------------ */
void field_init(void);
void field_reset(void);
void field_update(uint8_t keys, uint8_t pressed);
void field_paint(void);
void field_repaint(void);
void field_mini(uint8_t type, uint8_t ox, uint8_t oy);
uint8_t field_next(void);

/* --- hud.c -------------------------------------------------------------- */
void hud_init(void);
void hud_flush(void);
void put_tile(uint8_t x, uint8_t y, uint8_t tile, uint8_t pal);
void put_row(uint8_t x, uint8_t y, uint8_t w, const uint8_t *tiles, const uint8_t *attrs);
void text_at(uint8_t x, uint8_t y, const char *s, uint8_t pal);
void number_at(uint8_t x, uint8_t y, uint16_t value, uint8_t digits, uint8_t pal);
void screen_forget(void);
void screen_fill(uint8_t tile, uint8_t pal);
void field_band(uint8_t y0, uint8_t h);
void hud_layout(void);
void hud_paint(void);

/* --- sfx.c -------------------------------------------------------------- */
void sfx_init(void);
void sfx_update(void);
void sfx_move(void);
void sfx_rotate(void);
void sfx_lock(void);
void sfx_line(void);
void sfx_levelup(void);
void sfx_over(void);
void sfx_start(void);
void sfx_pause(void);

/* --- save.c ------------------------------------------------------------- */
void save_load(void);
void save_store(uint16_t value);

#endif
