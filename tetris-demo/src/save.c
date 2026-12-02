/*
 * save.c - Record persistente en SRAM (banco 0).
 *
 * Formato: 'T' 'D' + version + valor de 16 bits (little endian) + XOR de los
 * cinco bytes anteriores. Si la SRAM es nueva (0xFF) o el checksum no cuadra,
 * se ignora: mejor perder el record que arrancar con una puntuacion basura.
 */
#include "game.h"

static volatile uint8_t *const sram = (volatile uint8_t *)0xA000u;

static uint8_t checksum(void) {
    return (uint8_t)(sram[0] ^ sram[1] ^ sram[2] ^ sram[3] ^ sram[4]);
}

void save_load(void) {
    best = 0;
    ENABLE_RAM;
    SWITCH_RAM(0);

    if (sram[0] == 0x54 && sram[1] == 0x44 && sram[2] == 0x01 && checksum() == sram[5]) {
        best = (uint16_t)sram[3] | ((uint16_t)sram[4] << 8);
    }

    DISABLE_RAM;
}

void save_store(uint16_t value) {
    ENABLE_RAM;
    SWITCH_RAM(0);

    sram[0] = 0x54; /* 'T' */
    sram[1] = 0x44; /* 'D' */
    sram[2] = 0x01; /* version del formato */
    sram[3] = (uint8_t)(value & 0xFFu);
    sram[4] = (uint8_t)(value >> 8);
    sram[5] = checksum();

    DISABLE_RAM;
}
