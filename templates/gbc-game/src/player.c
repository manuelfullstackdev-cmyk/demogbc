/*
 * player.c - Movimiento y dibujo del jugador.
 *
 * El sprite mide 16x16 y esta formado por 4 sprites 8x8, asi que se dibuja con
 * move_metasprite_ex() usando los slots OAM 0-3 (el slot 0 tiene prioridad).
 */
#include "game.h"

#define PLAYER_STEP 2
#define PLAYER_MARGIN 8 /* radio del sprite (pivote 8,8) */

int16_t player_x = 80;
int16_t player_y = 80;

static uint8_t frame;
static uint8_t anim_timer;

void player_reset(void) {
    player_x = 80;
    player_y = 80;
    frame = 0;
    anim_timer = 0;
}

void player_update(uint8_t keys) {
    uint8_t moved = 0;

    if (keys & J_LEFT) {
        player_x -= PLAYER_STEP;
        moved = 1;
    }
    if (keys & J_RIGHT) {
        player_x += PLAYER_STEP;
        moved = 1;
    }
    if (keys & J_UP) {
        player_y -= PLAYER_STEP;
        moved = 1;
    }
    if (keys & J_DOWN) {
        player_y += PLAYER_STEP;
        moved = 1;
    }

    if (player_x < FIELD_LEFT + PLAYER_MARGIN) {
        player_x = FIELD_LEFT + PLAYER_MARGIN;
    }
    if (player_x > FIELD_RIGHT - PLAYER_MARGIN) {
        player_x = FIELD_RIGHT - PLAYER_MARGIN;
    }
    if (player_y < FIELD_TOP + PLAYER_MARGIN) {
        player_y = FIELD_TOP + PLAYER_MARGIN;
    }
    if (player_y > FIELD_BOTTOM - PLAYER_MARGIN) {
        player_y = FIELD_BOTTOM - PLAYER_MARGIN;
    }

    if (moved) {
        if (++anim_timer >= 6) {
            anim_timer = 0;
            frame ^= 1;
        }
    } else {
        anim_timer = 0;
        frame = 0;
    }
}

void player_draw(void) {
    move_metasprite_ex(hero_metasprites[frame], HERO_TILE_BASE, OAMF_PLAYER, 0,
                       SPR_X(player_x), SPR_Y(player_y));
}
