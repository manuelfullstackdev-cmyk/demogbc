/*
 * game.h - Estado compartido y contrato entre modulos.
 *
 * El juego es una arena de una sola pantalla: el fondo es estatico (360 tiles
 * cargados una vez) y todo el movimiento se hace con sprites. Ese es el patron
 * mas barato en GBC: cero escrituras de mapa por frame.
 */
#ifndef GAME_H
#define GAME_H

#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>

#include "gfx/tileset.h"
#include "gfx/hero.h"
#include "gfx/orb.h"

/* --- geometria en pixeles ------------------------------------------------ */
#define SCREEN_W 160
#define SCREEN_H 144
#define FIELD_LEFT 8    /* borde izquierdo jugable */
#define FIELD_RIGHT 152 /* borde derecho (exclusivo) */
#define FIELD_TOP 24    /* debajo del HUD y del muro superior */
#define FIELD_BOTTOM 136

/* --- indices de tiles del fondo (orden de gfx/tileset.png) --------------- */
#define T_FLOOR 0
#define T_FLOOR_ALT 1
#define T_WALL 2
#define T_WALL_TOP 3
#define T_DIGIT_0 4
#define T_A 14
#define T_B 15
#define T_C 16
#define T_E 17
#define T_G 18
#define T_H 19
#define T_I 20
#define T_M 21
#define T_N 22
#define T_O 23
#define T_P 24
#define T_R 25
#define T_S 26
#define T_T 27
#define T_V 28
#define T_W 29

/*
 * Reparto de los 8 KiB de tiles de la VRAM (dos mitades de 4 KiB por banco):
 *   - sprites: 0x8000 en adelante, siempre direccionables por indice.
 *   - fondo:   0x9000 en adelante (LCDC bit 4 = 0 -> los tiles 0-127 se leen en
 *              0x9000 y los 128-255 en 0x8800). Si se activa LCDCF_BG8000 las
 *              dos capas comparten 0x8000 y hay que repartir el espacio a mano.
 * Los indices de sprite arrancan despues del ultimo tile de fondo: asi una
 * misma constante no significa dos cosas distintas, aunque fisicamente cada
 * capa viva en su mitad (0x8000 los sprites, 0x9000 el fondo).
 */
#define HERO_TILE_BASE ((uint8_t)tileset_TILE_COUNT)
#define ORB_TILE_BASE ((uint8_t)(HERO_TILE_BASE + hero_TILE_COUNT))

#define PLAYER_SPRITES 4 /* 16x16 en modo 8x8 */
#define ORB_SPRITE_BASE PLAYER_SPRITES
#define ORB_COUNT 5

/*
 * GBDK no suma el margen de la OAM: move_metasprite_ex()/move_sprite() reciben
 * coordenadas OAM (pantalla + 8 en X, + 16 en Y). Los metasprites de png2asset
 * llevan el pivote en el centro del frame, asi que pasar SPR_X/SPR_Y deja el
 * sprite centrado exactamente en las coordenadas de juego.
 */
#define SPR_X(x) ((uint8_t)((x) + 8))
#define SPR_Y(y) ((uint8_t)((y) + 16))

/* Paletas CGB: 0 = heroe, 1 = orbes. */
#define OAMF_PLAYER OAMF_CGB_PAL0
#define OAMF_ORB OAMF_CGB_PAL1

typedef enum { ST_PLAY, ST_PAUSE, ST_OVER } game_state_t;

extern game_state_t game_state;
extern uint16_t score;
extern uint16_t best;
extern uint8_t time_left;
extern uint8_t combo;
extern uint8_t new_best;

/* main.c */
void game_reset(void);
uint8_t rnd8(void);

/* player.c */
extern int16_t player_x, player_y;
void player_reset(void);
void player_update(uint8_t keys);
void player_draw(void);

/* orbs.c */
void orbs_reset(void);
void orbs_update(void);
void orbs_draw(void);
int8_t orbs_hit(int16_t x, int16_t y);
void orbs_respawn(uint8_t index);

/* hud.c */
void draw_text(uint8_t x, uint8_t y, const char *s);
void draw_number(uint8_t x, uint8_t y, uint16_t value, uint8_t digits);
void hud_draw_labels(void);
void hud_update(void);
void hud_invalidate(void);

/* sfx.c */
void sfx_init(void);
void sfx_update(void);
void sfx_pickup(uint8_t level);
void sfx_start(void);
void sfx_over(void);
void sfx_new_best(void);
void sfx_pause(void);

/* save.c */
void save_load(void);
void save_store(uint16_t value);

#endif
