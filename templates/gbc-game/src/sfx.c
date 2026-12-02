/*
 * sfx.c - Efectos de sonido sin motor de audio.
 *
 * Canal 1 (pulso) para tonos con envolvente y canal 4 (ruido) para el game
 * over. Los valores de frecuencia son el registro de 11 bits del hardware:
 * f = 131072 / (2048 - x).
 */
#include <gb/gb.h>
#include <stdint.h>

static uint8_t arp_note;
static uint8_t arp_timer;

/* A6, E7, G7, C8 aproximadamente. */
static const uint16_t arp_notes[4] = {1923u, 1949u, 1964u, 1985u};

static void tone(uint16_t x, uint8_t volume, uint8_t decay) {
    NR11_REG = 0x80; /* duty 50% */
    NR12_REG = (uint8_t)((volume << 4) | (decay & 0x07));
    NR13_REG = (uint8_t)(x & 0xFFu);
    NR14_REG = (uint8_t)(0x80u | ((x >> 8) & 0x07u));
}

void sfx_init(void) {
    NR52_REG = 0x80; /* enciende la APU */
    NR50_REG = 0x77; /* volumen maestro izquierda/derecha */
    NR51_REG = 0xFF; /* todos los canales en ambos lados */
}

void sfx_pickup(uint8_t level) {
    uint16_t x = (uint16_t)(1700u + (uint16_t)level * 30u);

    if (x > 2040u) {
        x = 2040u;
    }
    tone(x, 12, 3);
}

void sfx_pause(void) {
    tone(1600u, 8, 4);
}

void sfx_start(void) {
    tone(1500u, 12, 5);
}

void sfx_over(void) {
    NR41_REG = 0x00;
    NR42_REG = 0xF3; /* volumen 15, envolvente descendente */
    NR43_REG = 0x55;
    NR44_REG = 0x80; /* trigger */
}

void sfx_new_best(void) {
    arp_note = 0;
    arp_timer = 1;
}

/* Avanza el arpegio del record; se llama una vez por tick de logica. */
void sfx_update(void) {
    if (!arp_timer) {
        return;
    }
    if (--arp_timer) {
        return;
    }
    if (arp_note >= 4) {
        return;
    }
    tone(arp_notes[arp_note], 13, 4);
    arp_note++;
    arp_timer = 6;
}
