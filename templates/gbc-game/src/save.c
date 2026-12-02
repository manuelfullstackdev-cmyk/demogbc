/*
 * save.c - Record persistente en SRAM (banco 0).
 *
 * Formato: "PZ" + version + valor de 16 bits + XOR de los 5 bytes anteriores.
 * Si la SRAM es nueva (0xFF) o el checksum no cuadra, se ignora.
 */
#include "game.h"

uint16_t best;

static volatile uint8_t *const sram = (volatile uint8_t *)0xA000u;

void save_load(void) {
    uint8_t sum;

    best = 0;
    ENABLE_RAM;
    SWITCH_RAM(0);

    if (sram[0] == 0x50 && sram[1] == 0x5A && sram[2] == 0x01) {
        sum = (uint8_t)(sram[0] ^ sram[1] ^ sram[2] ^ sram[3] ^ sram[4]);
        if (sum == sram[5]) {
            best = (uint16_t)sram[3] | ((uint16_t)sram[4] << 8);
            if (best > 9999u) {
                best = 0;
            }
        }
    }

    DISABLE_RAM;
}

void save_store(uint16_t value) {
    ENABLE_RAM;
    SWITCH_RAM(0);

    sram[0] = 0x50; /* 'P' */
    sram[1] = 0x5A; /* 'Z' */
    sram[2] = 0x01; /* version del formato */
    sram[3] = (uint8_t)(value & 0xFFu);
    sram[4] = (uint8_t)(value >> 8);
    sram[5] = (uint8_t)(sram[0] ^ sram[1] ^ sram[2] ^ sram[3] ^ sram[4]);

    DISABLE_RAM;
}
