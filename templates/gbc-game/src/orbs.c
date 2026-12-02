/*
 * orbs.c - Orbes recolectables.
 *
 * Posiciones sobre la rejilla de 8 px para que se vean centrados en los tiles,
 * y nunca aparecen encima del jugador (reintento acotado).
 */
#include "game.h"

typedef struct {
    uint8_t cx;
    uint8_t cy;
} orb_t;

static orb_t orbs[ORB_COUNT];
static uint8_t anim;
static uint8_t anim_timer;

static uint8_t far_from_player(uint8_t cx, uint8_t cy) {
    int16_t dx = (int16_t)cx - player_x;
    int16_t dy = (int16_t)cy - player_y;

    if (dx < 0) {
        dx = -dx;
    }
    if (dy < 0) {
        dy = -dy;
    }
    return (uint8_t)(dx >= 24 || dy >= 24);
}

static void place(orb_t *o) {
    uint8_t tries = 0;

    do {
        /* Centro del tile: columnas 1-18, filas 3-16. */
        o->cx = (uint8_t)(((rnd8() % 18) + 1) * 8 + 4);
        o->cy = (uint8_t)(((rnd8() % 14) + 3) * 8 + 4);
        tries++;
    } while (tries < 16 && !far_from_player(o->cx, o->cy));
}

void orbs_reset(void) {
    uint8_t i;

    for (i = 0; i < ORB_COUNT; i++) {
        place(&orbs[i]);
    }
    anim = 0;
    anim_timer = 0;
}

void orbs_update(void) {
    if (++anim_timer >= 10) {
        anim_timer = 0;
        anim ^= 1;
    }
}

void orbs_draw(void) {
    uint8_t i;

    for (i = 0; i < ORB_COUNT; i++) {
        move_metasprite_ex(orb_metasprites[anim], ORB_TILE_BASE, OAMF_ORB,
                           (uint8_t)(ORB_SPRITE_BASE + i),
                           SPR_X(orbs[i].cx), SPR_Y(orbs[i].cy));
    }
}

int8_t orbs_hit(int16_t x, int16_t y) {
    uint8_t i;

    for (i = 0; i < ORB_COUNT; i++) {
        int16_t dx = x - (int16_t)orbs[i].cx;
        int16_t dy = y - (int16_t)orbs[i].cy;

        if (dx < 0) {
            dx = -dx;
        }
        if (dy < 0) {
            dy = -dy;
        }
        if (dx < 10 && dy < 10) {
            return (int8_t)i;
        }
    }
    return -1;
}

void orbs_respawn(uint8_t index) {
    if (index < ORB_COUNT) {
        place(&orbs[index]);
    }
}
