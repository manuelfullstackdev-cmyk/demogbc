/*
 * sfx.c - Efectos por registros de la APU, sin motor de audio.
 *
 * Todo es "dispara y olvida": se escribe la envolvente y el hardware la apaga
 * solo, asi que ningun efecto bloquea el bucle ni llama a vsync(). Las
 * secuencias cortas (linea, subida de nivel, game over) avanzan en
 * sfx_update(), que se llama una vez por tick de logica.
 *
 * Los valores de frecuencia son el registro de 11 bits: f = 131072 / (2048 - x).
 */
#include <gb/gb.h>
#include <stdint.h>

#include "game.h"

static const uint16_t seq_clear[4] = {1798u, 1849u, 1881u, 1923u};
static const uint16_t seq_level[4] = {1881u, 1923u, 1949u, 1964u};
static const uint16_t seq_over[4] = {1923u, 1849u, 1700u, 1500u};

static const uint16_t *seq;
static uint8_t seq_len;
static uint8_t seq_pos;
static uint8_t seq_timer;

static void tone(uint16_t x, uint8_t volume, uint8_t decay) {
    NR11_REG = 0x80; /* duty 50% */
    NR12_REG = (uint8_t)((volume << 4) | (decay & 0x07u));
    NR13_REG = (uint8_t)(x & 0xFFu);
    NR14_REG = (uint8_t)(0x80u | ((x >> 8) & 0x07u));
}

static void play_seq(const uint16_t *notes, uint8_t len) {
    seq = notes;
    seq_len = len;
    seq_pos = 0;
    seq_timer = 1;
}

void sfx_init(void) {
    NR52_REG = 0x80; /* enciende la APU */
    NR50_REG = 0x77; /* volumen maestro izquierda/derecha */
    NR51_REG = 0xFF; /* todos los canales en ambos lados */
    seq = 0;
    seq_timer = 0;
}

void sfx_move(void) {
    tone(1900u, 4, 1);
}

void sfx_rotate(void) {
    tone(1650u, 6, 2);
}

void sfx_lock(void) {
    NR41_REG = 0x00;
    NR42_REG = 0x81; /* volumen 8, envolvente descendente */
    NR43_REG = 0x66; /* ruido mas bien grave */
    NR44_REG = 0x80;
}

void sfx_line(void) {
    play_seq(seq_clear, 4);
}

void sfx_levelup(void) {
    play_seq(seq_level, 4);
}

void sfx_start(void) {
    tone(1500u, 12, 5);
}

void sfx_pause(void) {
    tone(1600u, 8, 4);
}

void sfx_over(void) {
    NR41_REG = 0x00;
    NR42_REG = 0xF3;
    NR43_REG = 0x55;
    NR44_REG = 0x80;
    play_seq(seq_over, 4);
}

/* Avanza la secuencia en curso; una nota cada 5 ticks. */
void sfx_update(void) {
    if (!seq_timer) {
        return;
    }
    if (--seq_timer) {
        return;
    }
    if (seq_pos >= seq_len) {
        seq_timer = 0;
        return;
    }
    tone(seq[seq_pos], 12, 4);
    seq_pos++;
    seq_timer = (uint8_t)((seq_pos < seq_len) ? 5 : 0);
}
