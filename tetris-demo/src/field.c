/*
 * field.c - El tablero, las siete piezas y su caida.
 *
 * Cada pieza se guarda como una mascara de bits en una caja de n x n celdas
 * (n = 2 para O, 3 para el resto, 4 para I). Rotar es permutar esos bits, y
 * antes de dibujar se "desempaqueta" la mascara en cuatro pares (cx, cy), que
 * es lo que usan colision, dibujo y fantasma. Asi el mismo codigo sirve para
 * cajas de distinto tamano sin tablas de formas escritas a mano.
 */
#include <string.h>

#include "game.h"

#define CELLS ((uint16_t)FIELD_W * FIELD_H)

/* Mascaras base: el bit r*n+c es la celda (c, r) de la caja. */
static const uint16_t shape_base[8] = {
    0x0000,
    0x00F0, /* I: fila 1, cuatro celdas */
    0x000F, /* O: 2x2 (centrado en su caja, girar no lo mueve) */
    0x003A, /* T: .#. / ### */
    0x001E, /* S: .## / ##. */
    0x0033, /* Z: ##. / .## */
    0x0039, /* J: #.. / ### */
    0x003C  /* L: ..# / ### */
};
static const uint8_t shape_n[8] = {0, 4, 2, 3, 3, 3, 3, 3};

/* Rotaciones precalculadas en el arranque: 7 tipos x 4 angulos. */
static uint16_t shape_rot[8][4];

/* Celdas de la pieza activa, ya desempaquetadas. */
static int8_t cx[4];
static int8_t cy[4];

/*
 * Tablero: 10x18, 0 = vacio y 1..7 = pieza. No es static a proposito: los
 * tests de tools/ lo escriben por su direccion del .noi para forzar estados
 * limite (una linea a punto de caer, el tablero lleno) sin jugar la partida.
 */
uint8_t board[CELLS];

static uint8_t piece;    /* P_* o PIECE_NONE */
static uint8_t piece_rot;
static int8_t piece_x;
static int8_t piece_y;
static int8_t ghost_y;
static uint8_t next_piece;

static uint8_t bag[7];
static uint8_t bag_pos;

#define DROP_PERIOD(lv) (gravity[(lv)])

static const uint8_t gravity[11] = {0, 48, 43, 38, 33, 28, 23, 18, 13, 9, 6};
static const uint16_t line_score[5] = {0, 100, 300, 500, 800};

static uint16_t drop_timer;
static uint8_t soft_timer;
static uint8_t lock_timer;
static uint8_t lock_resets;
static uint8_t das_dir;
static uint8_t das_timer;

static uint32_t clear_rows;
static uint8_t clear_timer;
static uint8_t flash_on;
static uint8_t cleared_lines;

/*
 * Repintado incremental: solo se reescriben las filas del tablero que cambian
 * y las celdas que ocupan la pieza y su fantasma. Repintar las 180 celdas en
 * cada frame costaba ~150.000 ciclos (dos frames) porque SDCC indexa fatal.
 */
static uint8_t row_dirty[FIELD_H];
static int8_t last_px[4];
static int8_t last_py[4];
static int8_t last_gx[4];
static int8_t last_gy[4];
static uint8_t have_last;
static uint8_t row_tile[FIELD_W];
static uint8_t row_attr[FIELD_W];

static void mark_all_rows(void);
static void mark_clear_rows(void);

/* Desplazamientos que se prueban al girar si la rotacion no cabe tal cual. */
static const int8_t kicks[5][2] = {
    {0, 0}, {-1, 0}, {1, 0}, {-2, 0}, {0, -1}
};

/* ------------------------------------------------------------------------- */
/* Formas                                                                     */
/* ------------------------------------------------------------------------- */

static uint16_t rotate_mask(uint16_t m, uint8_t n) {
    uint16_t out = 0;
    uint8_t r, c;

    for (r = 0; r < n; r++) {
        for (c = 0; c < n; c++) {
            if (m & (uint16_t)(1u << (uint8_t)(r * n + c))) {
                out |= (uint16_t)(1u << (uint8_t)(c * n + (uint8_t)(n - 1 - r)));
            }
        }
    }
    return out;
}

static void shapes_init(void) {
    uint8_t t, k, n;

    for (t = 1; t <= 7; t++) {
        n = shape_n[t];
        shape_rot[t][0] = shape_base[t];
        for (k = 1; k < 4; k++) {
            shape_rot[t][k] = rotate_mask(shape_rot[t][k - 1], n);
        }
    }
}

/* Sin % ni /: con n de 2 a 4 el cociente lo pone el bucle y ahorra las
   divisiones de 16 bits de SDCC (~8.000 ciclos cada una). */
static void unpack(uint8_t type, uint8_t rot) {
    uint16_t m = shape_rot[type][rot];
    uint8_t n = shape_n[type];
    uint8_t r, c, k = 0;

    for (r = 0; r < n; r++) {
        for (c = 0; c < n; c++) {
            if (m & (uint16_t)(1u << (uint8_t)(r * n + c))) {
                cx[k] = (int8_t)c;
                cy[k] = (int8_t)r;
                k++;
            }
        }
    }
}

static uint8_t collides(int8_t px, int8_t py) {
    uint8_t k;

    for (k = 0; k < 4; k++) {
        int8_t x = (int8_t)(px + cx[k]);
        int8_t y = (int8_t)(py + cy[k]);

        if (x < 0 || x >= FIELD_W || y >= FIELD_H) {
            return 1;
        }
        if (y >= 0 && board[(uint16_t)y * FIELD_W + (uint8_t)x]) {
            return 1;
        }
    }
    return 0;
}

static void update_ghost(void) {
    int8_t y = piece_y;

    while (!collides(piece_x, (int8_t)(y + 1))) {
        y++;
    }
    ghost_y = y;
}

/*
 * Suma con tope. Todo en 16 bits a proposito: el codigo de 32 bits que genera
 * SDCC para esta suma usa `adc hl, de`, que el ensamblador de GBDK rechaza
 * ("Invalid Addressing Mode") y rompe la compilacion entera.
 */
static void add_score(uint16_t points) {
    if (score > (uint16_t)(65000u - points)) {
        score = 65000u;
    } else {
        score = (uint16_t)(score + points);
    }
    score_dirty = 1;
}

/* ------------------------------------------------------------------------- */
/* Bolsa de 7: cada pieza sale una vez antes de repetir                      */
/* ------------------------------------------------------------------------- */

static uint8_t bag_take(void) {
    uint8_t i, j, t;

    if (bag_pos >= 7) {
        for (i = 0; i < 7; i++) {
            bag[i] = (uint8_t)(i + 1);
        }
        for (i = 6; i > 0; i--) {
            j = (uint8_t)(rnd8() % (uint8_t)(i + 1));
            t = bag[i];
            bag[i] = bag[j];
            bag[j] = t;
        }
        bag_pos = 0;
    }
    return bag[bag_pos++];
}

/* ------------------------------------------------------------------------- */
/* Ciclo de la pieza                                                          */
/* ------------------------------------------------------------------------- */

static void spawn_piece(void) {
    piece = next_piece;
    next_piece = bag_take();
    piece_rot = 0;
    piece_x = 3;
    piece_y = 0;
    unpack(piece, 0);
    drop_timer = 0;
    soft_timer = 0;
    lock_timer = 0;
    lock_resets = 0;
    das_dir = 0;
    das_timer = 0;

    if (collides(piece_x, piece_y)) {
        piece = PIECE_NONE;
        game_over();
        return;
    }
    update_ghost();
    field_dirty = 1;
}

static uint8_t move_piece(int8_t dx, int8_t dy, uint8_t reset_lock) {
    if (collides((int8_t)(piece_x + dx), (int8_t)(piece_y + dy))) {
        return 0;
    }
    piece_x = (int8_t)(piece_x + dx);
    piece_y = (int8_t)(piece_y + dy);
    update_ghost();
    if (reset_lock && lock_timer && lock_resets < 8) {
        lock_timer = 12;
        lock_resets++;
    }
    field_dirty = 1;
    return 1;
}

static void rotate_piece(uint8_t cw) {
    uint8_t old_rot = piece_rot;
    uint8_t nr = (uint8_t)(cw ? ((piece_rot + 1) & 3) : ((piece_rot + 3) & 3));
    uint8_t i;

    unpack(piece, nr);
    for (i = 0; i < 5; i++) {
        int8_t nx = (int8_t)(piece_x + kicks[i][0]);
        int8_t ny = (int8_t)(piece_y + kicks[i][1]);

        if (ny >= 0 && !collides(nx, ny)) {
            piece_x = nx;
            piece_y = ny;
            piece_rot = nr;
            update_ghost();
            if (lock_timer && lock_resets < 8) {
                lock_timer = 12;
                lock_resets++;
            }
            field_dirty = 1;
            sfx_rotate();
            return;
        }
    }
    unpack(piece, old_rot);
}

static void hard_drop(void) {
    uint8_t cells = 0;

    while (!collides(piece_x, (int8_t)(piece_y + 1))) {
        piece_y++;
        cells++;
    }
    add_score((uint16_t)((uint16_t)cells * 2u));
    field_dirty = 1;
}

/* ------------------------------------------------------------------------- */
/* Lineas                                                                     */
/* ------------------------------------------------------------------------- */

static uint32_t full_rows(void) {
    uint32_t m = 0;
    uint8_t x, y;

    for (y = 0; y < FIELD_H; y++) {
        uint8_t full = 1;

        for (x = 0; x < FIELD_W; x++) {
            if (!board[(uint16_t)y * FIELD_W + x]) {
                full = 0;
                break;
            }
        }
        if (full) {
            m |= (uint32_t)1 << y;
        }
    }
    return m;
}

static void remove_rows(uint32_t mask) {
    int8_t y;
    int8_t dst = FIELD_H - 1;
    uint8_t x;

    for (y = FIELD_H - 1; y >= 0; y--) {
        if (mask & ((uint32_t)1 << y)) {
            continue;
        }
        if (dst != y) {
            for (x = 0; x < FIELD_W; x++) {
                board[(uint16_t)dst * FIELD_W + x] = board[(uint16_t)y * FIELD_W + x];
            }
        }
        dst--;
    }
    while (dst >= 0) {
        for (x = 0; x < FIELD_W; x++) {
            board[(uint16_t)dst * FIELD_W + x] = 0;
        }
        dst--;
    }
    mark_all_rows();
}

static void lock_piece(void) {
    uint8_t k;

    for (k = 0; k < 4; k++) {
        int8_t x = (int8_t)(piece_x + cx[k]);
        int8_t y = (int8_t)(piece_y + cy[k]);

        if (x >= 0 && x < FIELD_W && y >= 0 && y < FIELD_H) {
            board[(uint16_t)y * FIELD_W + (uint8_t)x] = piece;
            row_dirty[(uint8_t)y] = 1;
        }
    }
    piece = PIECE_NONE;
    sfx_lock();

    clear_rows = full_rows();
    field_dirty = 1;
    if (clear_rows) {
        uint32_t m = clear_rows;

        cleared_lines = 0;
        while (m) {
            cleared_lines = (uint8_t)(cleared_lines + (uint8_t)(m & 1u));
            m >>= 1;
        }
        game_state = ST_CLEAR;
        clear_timer = 18;
        flash_on = 1;
        mark_clear_rows(); /* el primer frame del borrado ya sale en blanco */
        sfx_line();
    } else {
        spawn_piece();
    }
}

/* ------------------------------------------------------------------------- */
/* API                                                                        */
/* ------------------------------------------------------------------------- */

void field_reset(void) {
    memset(board, 0, sizeof(board));
    bag_pos = 7; /* fuerza barajar en el primer bag_take */
    piece = PIECE_NONE;
    clear_rows = 0;
    clear_timer = 0;
    flash_on = 0;
    cleared_lines = 0;
    das_dir = 0;
    das_timer = 0;
    lock_timer = 0;
    lock_resets = 0;
    next_piece = bag_take();
    spawn_piece();
    have_last = 0;
    mark_all_rows();
    field_dirty = 1;
}

uint8_t field_next(void) {
    return next_piece;
}

void field_update(uint8_t keys, uint8_t pressed) {
    uint8_t dir;

    if (game_state == ST_CLEAR) {
        if (clear_timer) {
            clear_timer--;
        }
        if ((clear_timer & 3u) == 0u) {
            flash_on ^= 1;
            mark_clear_rows();
            field_dirty = 1;
        }
        if (!clear_timer) {
            remove_rows(clear_rows);
            clear_rows = 0;
            add_score((uint16_t)(line_score[cleared_lines] * level));
            lines_total = (uint16_t)(lines_total + cleared_lines);            {
                uint8_t lv = (uint8_t)(1u + (uint8_t)(lines_total / 10u));

                if (lv > 10) {
                    lv = 10;
                }
                if (lv != level) {
                    level = lv;
                    sfx_levelup();
                }
            }
            game_state = ST_PLAY;
            field_dirty = 1;
            spawn_piece();
        }
        return;
    }

    if (game_state != ST_PLAY || piece == PIECE_NONE) {
        return;
    }

    /* --- giro y caida dura ------------------------------------------- */
    if (pressed & J_UP) {
        rotate_piece(1);
    } else if (pressed & J_B) {
        rotate_piece(0);
    } else if (pressed & J_A) {
        hard_drop();
        lock_piece();
        return;
    }

    /* --- desplazamiento lateral con repeticion (DAS) ------------------ */
    dir = 0;
    if (keys & J_LEFT) {
        dir = 1;
    } else if (keys & J_RIGHT) {
        dir = 2;
    }

    if (dir != das_dir) {
        das_dir = dir;
        if (dir) {
            das_timer = 14;
            if (move_piece((int8_t)(dir == 1 ? -1 : 1), 0, 1)) {
                sfx_move();
            }
        }
    } else if (dir) {
        if (das_timer) {
            das_timer--;
        } else {
            if (move_piece((int8_t)(dir == 1 ? -1 : 1), 0, 1)) {
                sfx_move();
            }
            das_timer = 3;
        }
    }

    /* --- caida suave ------------------------------------------------- */
    if (keys & J_DOWN) {
        soft_timer++;
        if (soft_timer >= 2) {
            soft_timer = 0;
            if (move_piece(0, 1, 0)) {
                add_score(1);
            } else if (!lock_timer) {
                lock_timer = 12;
            }
        }
    } else {
        soft_timer = 0;
    }

    /* --- gravedad ----------------------------------------------------- */
    drop_timer++;
    if (drop_timer >= DROP_PERIOD(level)) {
        drop_timer = 0;
        if (move_piece(0, 1, 0)) {
            lock_timer = 0;
        } else if (!lock_timer) {
            lock_timer = 12;
        }
    }

    /* --- pestillo (lock delay) ---------------------------------------- */
    if (lock_timer) {
        lock_timer--;
        if (!lock_timer) {
            lock_piece();
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Dibujo                                                                     */
/* ------------------------------------------------------------------------- */

static void mark_all_rows(void) {
    uint8_t y;

    for (y = 0; y < FIELD_H; y++) {
        row_dirty[y] = 1;
    }
}

/* Solo las filas que se estan borrando (para el parpadeo). */
static void mark_clear_rows(void) {
    uint8_t y;

    for (y = 0; y < FIELD_H; y++) {
        if (clear_rows & ((uint32_t)1 << y)) {
            row_dirty[y] = 1;
        }
    }
}

static void paint_board_cell(uint8_t x, uint8_t y) {
    uint8_t v = board[(uint16_t)y * FIELD_W + x];

    if (v) {
        put_tile((uint8_t)(FIELD_X + x), (uint8_t)(FIELD_Y + y), T_BLOCK, v);
    } else {
        put_tile((uint8_t)(FIELD_X + x), (uint8_t)(FIELD_Y + y), T_CELL, 0);
    }
}

/* Devuelve al tablero las celdas que ocupaban la pieza y su fantasma. */
static void erase_last_overlay(void) {
    uint8_t k;

    if (!have_last) {
        return;
    }
    for (k = 0; k < 4; k++) {
        if (last_px[k] >= 0) {
            paint_board_cell((uint8_t)last_px[k], (uint8_t)last_py[k]);
        }
    }
    for (k = 0; k < 4; k++) {
        if (last_gx[k] >= 0) {
            paint_board_cell((uint8_t)last_gx[k], (uint8_t)last_gy[k]);
        }
    }
    have_last = 0;
}

/* Filas que se repintan como maximo por tick, para que el tick quepa en un
   frame y no se pierda ninguna pulsacion. */
#define ROWS_PER_PAINT 4

void field_paint(void) {
    int8_t y;
    uint8_t x, k, v;
    /* Durante un borrado el juego no acepta entradas: se pinta el tablero
       entero de una vez para que el parpadeo no llegue tarde. */
    uint8_t budget = (game_state == ST_CLEAR) ? FIELD_H : ROWS_PER_PAINT;

    erase_last_overlay();

    for (y = FIELD_H - 1; y >= 0; y--) {
        if (!row_dirty[y]) {
            continue;
        }
        row_dirty[y] = 0;
        budget--;
        for (x = 0; x < FIELD_W; x++) {
            v = board[(uint16_t)y * FIELD_W + x];
            /* El parpadeo va ANTES que el bloque: una fila a punto de borrarse
               esta llena, y si se mira el bloque primero nunca sale en blanco. */
            if (game_state == ST_CLEAR && flash_on &&
                (clear_rows & ((uint32_t)1 << y))) {
                row_tile[x] = T_FLASH;
                row_attr[x] = 0;
            } else if (v) {
                row_tile[x] = T_BLOCK;
                row_attr[x] = v;
            } else {
                row_tile[x] = T_CELL;
                row_attr[x] = 0;
            }
        }
        put_row((uint8_t)FIELD_X, (uint8_t)(FIELD_Y + y), FIELD_W, row_tile, row_attr);
        if (!budget) {
            break;
        }
    }
    for (y = 0; y < FIELD_H; y++) {
        if (row_dirty[y]) {
            field_dirty = 1; /* quedan filas: otro pase en el siguiente tick */
            break;
        }
    }

    if (piece == PIECE_NONE) {
        return;
    }
    if (ghost_y != piece_y) {
        for (k = 0; k < 4; k++) {
            last_gx[k] = (int8_t)(piece_x + cx[k]);
            last_gy[k] = (int8_t)(ghost_y + cy[k]);
            put_tile((uint8_t)(FIELD_X + last_gx[k]), (uint8_t)(FIELD_Y + last_gy[k]),
                     T_GHOST, piece);
        }
    } else {
        for (k = 0; k < 4; k++) {
            last_gx[k] = -1;
            last_gy[k] = -1;
        }
    }
    for (k = 0; k < 4; k++) {
        last_px[k] = (int8_t)(piece_x + cx[k]);
        last_py[k] = (int8_t)(piece_y + cy[k]);
        put_tile((uint8_t)(FIELD_X + last_px[k]), (uint8_t)(FIELD_Y + last_py[k]),
                 T_BLOCK, piece);
    }
    have_last = 1;
}

/* Repintado completo: al arrancar, al reanudar y al cambiar de pantalla. */
void field_repaint(void) {
    have_last = 0;
    mark_all_rows();
    field_dirty = 1;
}

void field_mini(uint8_t type, uint8_t ox, uint8_t oy) {
    uint16_t m;
    uint8_t n, r, c;
    int8_t minx, miny, maxx, maxy, dx, dy;

    if (type < 1 || type > 7) {
        return;
    }
    m = shape_rot[type][0];
    n = shape_n[type];
    minx = 3;
    miny = 3;
    maxx = 0;
    maxy = 0;

    for (r = 0; r < n; r++) {
        for (c = 0; c < n; c++) {
            if (m & (uint16_t)(1u << (uint8_t)(r * n + c))) {
                if ((int8_t)c < minx) {
                    minx = (int8_t)c;
                }
                if ((int8_t)r < miny) {
                    miny = (int8_t)r;
                }
                if ((int8_t)c > maxx) {
                    maxx = (int8_t)c;
                }
                if ((int8_t)r > maxy) {
                    maxy = (int8_t)r;
                }
            }
        }
    }

    dx = (int8_t)((4 - (maxx - minx + 1)) / 2);
    dy = (int8_t)((4 - (maxy - miny + 1)) / 2);
    for (r = 0; r < n; r++) {
        for (c = 0; c < n; c++) {
            if (m & (uint16_t)(1u << (uint8_t)(r * n + c))) {
                put_tile((uint8_t)(ox + dx + (int8_t)c - minx),
                         (uint8_t)(oy + dy + (int8_t)r - miny), T_BLOCK, type);
            }
        }
    }
}

/* Llamado una vez desde main() antes de encender la pantalla. */
void field_init(void) {
    shapes_init();
}
