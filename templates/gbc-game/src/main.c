/*
 * main.c - Arranque, paletas CGB, bucle principal y maquina de estados.
 *
 * Puntos clave de optimizacion que ilustra este archivo:
 *   - El fondo se sube una sola vez con HDMA (CGB) o memcpy (DMG).
 *   - En doble velocidad el VBlank llega a ~120 Hz, asi que la logica corre a
 *     60 Hz saltando un frame de cada dos.
 *   - El HUD solo escribe en VRAM cuando cambia un valor.
 */
#include <string.h>

#include "game.h"
#include "gfx/level.h"

game_state_t game_state;
uint16_t score;
uint8_t time_left;
uint8_t combo;
uint8_t new_best;

static uint8_t prev_keys;
static uint8_t second_timer;
static uint8_t combo_timer;
static uint8_t blink_timer;
static uint8_t blink_on;
static uint16_t rng_state = 0x2A57u;

/*
 * Paletas 0-3 de fondo: suelo, decoracion, muros, HUD.
 *
 * png2asset numera los colores del PNG por luminancia: el valor 0 va al color
 * mas claro y el 3 al mas oscuro. El fondo del dibujo (BG_COLORS[0]) es el
 * oscuro, o sea que cae en el valor 3; por eso cada paleta se escribe de claro
 * a oscuro y la entrada 3 coincide con el fondo del arte.
 */
static const palette_color_t bg_palettes[16] = {
    RGB8(150, 206, 255), RGB8(62, 104, 180),  RGB8(26, 36, 74),   RGB8(10, 14, 30),
    RGB8(232, 170, 255), RGB8(126, 62, 170),  RGB8(48, 24, 92),   RGB8(10, 14, 30),
    RGB8(210, 200, 255), RGB8(96, 86, 140),   RGB8(44, 38, 66),   RGB8(8, 8, 18),
    RGB8(255, 255, 255), RGB8(180, 180, 190), RGB8(60, 60, 70),   RGB8(0, 0, 0),
};

/*
 * Paletas 0-1 de sprite: heroe cian, orbe naranja.
 * Orden de entradas: 0 transparente, 1 brillo, 2 cuerpo, 3 contorno/nucleo.
 */
static const palette_color_t spr_palettes[8] = {
    RGB8(0, 0, 0),   RGB8(225, 250, 255), RGB8(90, 215, 235),  RGB8(18, 70, 100),
    RGB8(0, 0, 0),   RGB8(255, 240, 180), RGB8(240, 140, 20),  RGB8(120, 50, 0),
};

/* Pulso del nucleo del orbe: reescribe una entrada de paleta, no el tile. */
static const uint16_t orb_pulse[4] = {
    RGB8(255, 240, 120), RGB8(255, 190, 60), RGB8(255, 120, 40), RGB8(255, 240, 200),
};
static uint8_t pulse_timer;
static uint8_t pulse_index;

static uint8_t attrs[20 * 18];

/* ------------------------------------------------------------------------- */
/* Utilidades de bajo nivel                                                   */
/* ------------------------------------------------------------------------- */

uint8_t rnd8(void) {
    rng_state ^= (uint16_t)(rng_state << 7);
    rng_state ^= (uint16_t)(rng_state >> 9);
    rng_state ^= (uint16_t)(rng_state << 8);
    return (uint8_t)rng_state;
}

/*
 * Copia a VRAM con DMA general (CGB) o memcpy (DMG). El DMA exige que el
 * origen este en 0000-7FF0 o A000-DFF0, que el destino este en 8000-9FF0 y
 * que el tamano sea multiplo de 16 bytes.
 *
 * OJO: HDMA5F_BUSY (0x80) significa en realidad "transferencia NO activa".
 * Tras un DMA general el registro vale 0xFF, asi que esperar por ese bit
 * cuelga el programa en hardware real. El DMA general detiene la CPU hasta
 * terminar: no hay nada que esperar.
 */
static void vram_copy(uint16_t dest, const uint8_t *src, uint16_t len) {
    /*
     * El DMA general ignora los 4 bits bajos de origen y destino (los registros
     * solo guardan la parte alta). Si el array de tiles no esta alineado a 16
     * bytes, la copia empieza unos bytes antes y la imagen sale desplazada.
     * png2asset no garantiza esa alineacion, asi que en ese caso se copia a
     * mano (solo es legal con la LCD apagada, y aqui lo esta).
     */
    if (_cpu != CGB_TYPE || (((uint16_t)src | dest | len) & 0x0Fu)) {
        memcpy((void *)dest, src, len);
        return;
    }
    HDMA1_REG = (uint8_t)((uint16_t)src >> 8);
    HDMA2_REG = (uint8_t)((uint16_t)src & 0xF0u);
    HDMA3_REG = (uint8_t)(0x80u | ((dest >> 8) & 0x1Fu));
    HDMA4_REG = (uint8_t)(dest & 0xF0u);
    HDMA5_REG = (uint8_t)((len >> 4) - 1u);
}

static void init_cgb(void) {
    if (_cpu != CGB_TYPE) {
        return;
    }
    cpu_fast();
    set_bkg_palette(0, 4, bg_palettes);
    set_sprite_palette(0, 2, spr_palettes);
}

/*
 * Carga los tiles con DMA. Ojo con las dos zonas de VRAM que usa GBDK:
 *   - sprites: siempre 0x8000 + indice*16 (direccionamiento sin signo);
 *   - fondo: con LCDC bit4 = 0 (el valor que deja crt0) los indices 0-127
 *     viven en 0x9000, que es donde tambien escribe set_bkg_data(). Si se
 *     copiaran a 0x8000 el fondo mostraria basura.
 */
static void load_tiles(void) {
    VBK_REG = 0;
    vram_copy(0x9000u, tileset_tiles, (uint16_t)(tileset_TILE_COUNT * 16u));
    vram_copy((uint16_t)(0x8000u + (uint16_t)HERO_TILE_BASE * 16u), hero_tiles,
              (uint16_t)(hero_TILE_COUNT * 16u));
    vram_copy((uint16_t)(0x8000u + (uint16_t)ORB_TILE_BASE * 16u), orb_tiles,
              (uint16_t)(orb_TILE_COUNT * 16u));
}

/* Atributos por celda: 4 paletas de fondo en uso (necesita CGB). */
static void build_attrs(void) {
    uint8_t x, y, p;

    for (y = 0; y < 18; y++) {
        for (x = 0; x < 20; x++) {
            if (y == 0) {
                p = 3; /* HUD */
            } else if (y == 1) {
                p = 1; /* linea de acento */
            } else if (y == 2 || y == 17 || x == 0 || x == 19) {
                p = 2; /* muros */
            } else if (((x % 6) == 3) && ((y % 5) == 0)) {
                p = 1; /* estrellas decorativas */
            } else {
                p = 0; /* suelo */
            }
            attrs[(uint16_t)y * 20u + x] = p;
        }
    }
    if (_cpu == CGB_TYPE) {
        set_bkg_attributes(0, 0, 20, 18, attrs);
    }
}

static void restore_row(uint8_t x, uint8_t y, uint8_t w) {
    set_bkg_tiles(x, y, w, 1, &level_map[(uint16_t)y * 20u + x]);
}

static void enter_over(void) {
    game_state = ST_OVER;
    hide_sprites_range(0, (uint8_t)(PLAYER_SPRITES + ORB_COUNT));

    if (score > best) {
        best = score;
        new_best = 1;
        save_store(best);
        sfx_new_best();
    } else {
        new_best = 0;
        sfx_over();
    }

    if (new_best) {
        draw_text(6, 5, "NEW BEST");
    }
    draw_text(5, 7, "GAME OVER");
    draw_text(4, 9, "SCORE");
    draw_number(11, 9, score, 4);
    draw_text(4, 11, "BEST");
    draw_number(11, 11, best, 4);
    draw_text(4, 13, "PRESS START");
    blink_timer = 0;
    blink_on = 1;
}

/* ------------------------------------------------------------------------- */
/* Inicializacion y bucle                                                     */
/* ------------------------------------------------------------------------- */

void game_reset(void) {
    score = 0;
    combo = 1;
    time_left = 60;
    new_best = 0;
    second_timer = 0;
    combo_timer = 0;
    blink_timer = 0;
    blink_on = 0;

    player_reset();
    orbs_reset();

    set_bkg_tiles(0, 0, 20, 18, level_map);
    hud_invalidate();
    hud_draw_labels();
    hud_update();

    game_state = ST_PLAY;
}

static void tick(void) {
    uint8_t keys = joypad();
    uint8_t pressed = (uint8_t)(keys & (uint8_t)~prev_keys);
    prev_keys = keys;

    switch (game_state) {
    case ST_PLAY:
        if (pressed & J_START) {
            game_state = ST_PAUSE;
            draw_text(7, 8, "PAUSE");
            sfx_pause();
            return;
        }

        player_update(keys);
        orbs_update();

        {
            int8_t hit = orbs_hit(player_x, player_y);
            if (hit >= 0) {
                orbs_respawn((uint8_t)hit);
                score = (uint16_t)(score + 10u * combo);
                if (score > 9999u) {
                    score = 9999u;
                }
                combo = (combo < 8) ? (uint8_t)(combo + 1) : 8;
                combo_timer = 90;
                sfx_pickup(combo);
            }
        }

        if (combo_timer && --combo_timer == 0) {
            combo = 1;
        }

        if (++second_timer >= 60) {
            second_timer = 0;
            if (time_left) {
                time_left--;
            }
            if (!time_left) {
                enter_over();
                return;
            }
        }

        if (_cpu == CGB_TYPE && ++pulse_timer >= 12) {
            pulse_timer = 0;
            pulse_index = (uint8_t)((pulse_index + 1) & 3);
            set_sprite_palette_entry(1, 3, orb_pulse[pulse_index]);
        }

        hud_update();
        player_draw();
        orbs_draw();
        break;

    case ST_PAUSE:
        if (pressed & J_START) {
            game_state = ST_PLAY;
            restore_row(7, 8, 5);
            sfx_start();
        }
        break;

    case ST_OVER:
        if (pressed & J_START) {
            game_reset();
            sfx_start();
            break;
        }
        if (++blink_timer >= 24) {
            blink_timer = 0;
            blink_on ^= 1;
            if (blink_on) {
                draw_text(4, 13, "PRESS START");
            } else {
                restore_row(4, 13, 11);
            }
        }
        break;
    }

    sfx_update();
}

void main(void) {
    uint8_t half = 0;

    DISPLAY_OFF;
    SPRITES_8x8;

    init_cgb();
    load_tiles();
    build_attrs();

    sfx_init();
    save_load();

    /* Semilla barata: DIV corre a 16 kHz y no esta inicializado. */
    rng_state = (uint16_t)(DIV_REG | ((uint16_t)DIV_REG << 8)) ^ 0x2A57u;

    game_reset();

    hide_sprites_range(0, MAX_HARDWARE_SPRITES);
    SHOW_BKG;
    SHOW_SPRITES;
    DISPLAY_ON;

    while (1) {
        vsync();
        if (_cpu == CGB_TYPE) {
            /* VBlank a ~120 Hz: la logica se queda en 60 Hz. */
            half ^= 1;
            if (half) {
                continue;
            }
        }
        tick();
    }
}
