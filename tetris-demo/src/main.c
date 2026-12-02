/*
 * main.c - Arranque, paletas CGB, pantalla de titulo y bucle principal.
 *
 * El juego corre a 60 Hz (sin doble velocidad: un Tetris no necesita mas CPU
 * y asi la gravedad y el DAS se cuentan en frames reales). El orden del bucle
 * es vsync -> input -> logica -> repintado, de modo que las escrituras de VRAM
 * del cambio empiezan al principio del VBlank.
 */
#include "game.h"

game_state_t game_state;
uint16_t score;
uint16_t best;
uint16_t lines_total;
uint8_t level;
uint8_t field_dirty;
uint8_t score_dirty;




static uint16_t rng_state;
static uint8_t blink_timer;
static uint8_t blink_on;

static const char title_text[] = "TETRIS";

/*
 * Ocho paletas de fondo. La entrada i es el valor i del tile (png2asset numera
 * por luminancia: 0 = mas claro del PNG, pero aqui el PNG se dibujo de modo que
 * el valor 0 es el fondo). En las paletas de pieza la entrada 0 es el azul del
 * tablero: asi las esquinas del bloque y el hueco del fantasma se funden con
 * el campo.
 */
static const palette_color_t bg_pal[32] = {
    /* 0: panel, texto y separador */
    RGB8(10, 12, 28), RGB8(60, 70, 110), RGB8(140, 150, 190), RGB8(245, 248, 255),
    /* 1: I cian */
    RGB8(10, 12, 28), RGB8(150, 245, 255), RGB8(40, 185, 235), RGB8(10, 80, 140),
    /* 2: O amarillo */
    RGB8(10, 12, 28), RGB8(255, 250, 180), RGB8(245, 205, 40), RGB8(160, 110, 0),
    /* 3: T magenta */
    RGB8(10, 12, 28), RGB8(255, 195, 240), RGB8(215, 75, 180), RGB8(120, 20, 95),
    /* 4: S verde */
    RGB8(10, 12, 28), RGB8(200, 255, 170), RGB8(80, 200, 85), RGB8(20, 105, 40),
    /* 5: Z rojo */
    RGB8(10, 12, 28), RGB8(255, 185, 175), RGB8(230, 75, 60), RGB8(135, 20, 20),
    /* 6: J azul */
    RGB8(10, 12, 28), RGB8(175, 205, 255), RGB8(65, 115, 235), RGB8(20, 40, 135),
    /* 7: L naranja */
    RGB8(10, 12, 28), RGB8(255, 215, 165), RGB8(245, 135, 30), RGB8(145, 60, 5)
};

uint8_t rnd8(void) {
    rng_state ^= (uint16_t)(rng_state << 7);
    rng_state ^= (uint16_t)(rng_state >> 9);
    rng_state ^= (uint16_t)(rng_state << 8);
    return (uint8_t)rng_state;
}

/*
 * Cambio de pantalla atomico: con la LCD apagada la VRAM no tiene restriccion
 * de VBlank, asi que se vuelca el mapa entero y se enciende otra vez. El
 * jugador ve un parpadeo de un frame en vez de un barrido de filas a medias.
 */
static void commit_screen(void) {
    DISPLAY_OFF;
    while (hud_dirty) {
        hud_flush();
    }
    DISPLAY_ON;
}

/* Pinta las filas pendientes sin presupuesto: solo se usa con la LCD apagada. */
static void field_flush_all(void) {
    while (field_dirty) {
        field_dirty = 0;
        field_paint();
    }
}

static void blink_off(uint8_t x0, uint8_t x1, uint8_t y) {
    uint8_t x;

    for (x = x0; x <= x1; x++) {
        put_tile(x, y, T_PANEL, 0);
    }
}

static void draw_title(void) {
    uint8_t i;

    screen_forget();
    screen_fill(T_PANEL, 0);

    /* TETRIS, una letra por paleta de pieza. */
    for (i = 0; i < 6; i++) {
        put_tile((uint8_t)(7 + i), 3,
                 (uint8_t)(T_A + (uint8_t)(title_text[i] - 'A')),
                 (uint8_t)(1 + i));
    }
    text_at(6, 5, "DEMO GBC", 0);

    field_mini(P_I, 1, 7);
    field_mini(P_O, 16, 2);
    field_mini(P_T, 2, 12);
    field_mini(P_L, 15, 11);

    text_at(4, 10, "PRESS START", 0);
    text_at(7, 15, "HI", 0);
    number_at(10, 15, best, 5, 0);

    blink_on = 1;
    blink_timer = 0;
}

void game_start(void) {

    score = 0;
    lines_total = 0;
    level = 1;
    score_dirty = 1;

    /* La pantalla de titulo ocupa todo: nada de la sombra sirve ya. */
    screen_forget();
    hud_layout();
    field_reset();
    game_state = ST_PLAY;
    field_flush_all();
    commit_screen();
    sfx_start();
}

static void pause_draw(void) {
    field_band(7, 3);
    text_at(2, 8, "PAUSE", 0);
}

void game_over(void) {
    uint8_t is_best = 0;

    game_state = ST_OVER;
    field_flush_all(); /* deja el tablero final antes de taparlo */

    if (score > best) {
        best = score;
        save_store(best);
        is_best = 1;
    }

    field_band(3, 12);
    text_at(1, 4, "GAME OVER", 0);
    text_at(3, 6, "SCORE", 0);
    number_at(2, 7, score, 5, 0);
    text_at(3, 9, "LINES", 0);
    number_at(3, 10, (uint16_t)((lines_total > 999u) ? 999u : lines_total), 3, 0);
    text_at(2, 12, "START", 0);
    if (is_best) {
        text_at(1, 14, "NEW BEST", 0);
    }

    blink_on = 1;
    blink_timer = 0;
    field_dirty = 0;
    score_dirty = 1;
    commit_screen();
    sfx_over();
}

static void tick(uint8_t keys, uint8_t pressed) {
    switch (game_state) {
    case ST_TITLE:
        if (++blink_timer >= 30) {
            blink_timer = 0;
            blink_on ^= 1;
            if (blink_on) {
                text_at(4, 10, "PRESS START", 0);
            } else {
                blink_off(4, 14, 10);
            }
        }
        if (pressed & J_START) {
            game_start();
        }
        break;

    case ST_PLAY:
        if (pressed & J_START) {
            game_state = ST_PAUSE;
            field_dirty = 0; /* el cartel tapa el campo: no lo repintes encima */
            pause_draw();
            sfx_pause();
        } else {
            field_update(keys, pressed);
        }
        break;

    case ST_PAUSE:
        if (pressed & J_START) {
            game_state = ST_PLAY;
            field_repaint();
        }
        break;

    case ST_CLEAR:
        field_update(keys, pressed);
        break;

    case ST_OVER:
        if (++blink_timer >= 30) {
            blink_timer = 0;
            blink_on ^= 1;
            if (blink_on) {
                text_at(2, 12, "START", 0);
            } else {
                blink_off(2, 6, 12);
            }
        }
        if (pressed & J_START) {
            draw_title();
            game_state = ST_TITLE;
            commit_screen();
        }
        break;

    default:
        break;
    }

    if (score_dirty) {
        score_dirty = 0;
        hud_paint();
    }
    if (field_dirty) {
        field_dirty = 0;
        field_paint();
    }
    sfx_update();
}

void main(void) {
    uint8_t keys;
    uint8_t pressed;
    uint8_t prev = 0;

    DISPLAY_OFF;
    SPRITES_8x8;

    field_init();
    hud_init();
    set_bkg_data(0, tileset_TILE_COUNT, tileset_tiles);
    if (_cpu == CGB_TYPE) {
        set_bkg_palette(0, 8, bg_pal);
    }

    sfx_init();
    save_load();

    /* Semilla: DIV corre a 16 kHz y no esta inicializado al arrancar. */
    rng_state = (uint16_t)(DIV_REG | ((uint16_t)DIV_REG << 8)) ^ 0x9E37u;
    if (!rng_state) {
        rng_state = 0x9E37u;
    }

    hide_sprites_range(0, 40);
    game_state = ST_TITLE;
    draw_title();

    /* Con la LCD aun apagada no hay ventana de VBlank que respetar: se vuelca
       el mapa entero para que la primera pantalla ya salga completa. */
    while (hud_dirty) {
        hud_flush();
    }

    SHOW_BKG;
    DISPLAY_ON;

    while (1) {
        vsync();
        /* Unico punto que toca VRAM: el mapa entero por DMA, al principio del
           VBlank. Fuera de esta ventana la PPU descarta lo que se le escriba. */
        if (hud_dirty) {
            hud_flush();
        }
        keys = joypad();
        pressed = (uint8_t)(keys & (uint8_t)~prev);
        prev = keys;
        tick(keys, pressed);
    }
}
