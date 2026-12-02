#!/usr/bin/env python3
"""
gbemu.py - Interprete SM83 + PPU minimo, sin dependencias externas.

No pretende ser ciclo-exacto ni sustituir a un emulador real: su objetivo es
poder arrancar una ROM, dejar correr N frames y leer el estado observable
(VRAM, OAM, paletas, registros) en entornos donde no hay PyBoy ni mGBA.
Cubre lo que usan los juegos de GBDK: cartuchos MBC1/MBC5 con SRAM, doble
velocidad, GDMA/HDMA de VRAM, paletas CGB y entrada de botones.

Uso:
    python scripts/gbemu.py rom.gbc --frames 120 --screenshot shot.png
    python scripts/gbemu.py rom.gbc --frames 120 --json

API:
    gb = GB(rom_bytes); gb.set_keys(["start"]); gb.run_frames(60)
    gb.oam, gb.vram[0], gb.bg_tile(x, y), gb.palette_rgb(0, 1)
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

FLAG_Z = 0x80
FLAG_N = 0x40
FLAG_H = 0x20
FLAG_C = 0x10

# Nombre logico -> bit del registro P1 (activo a bajo nivel)
KEY_BITS = {
    "right": (0, 0x01),
    "left": (0, 0x02),
    "up": (0, 0x04),
    "down": (0, 0x08),
    "a": (1, 0x01),
    "b": (1, 0x02),
    "select": (1, 0x04),
    "start": (1, 0x08),
}

RAM_SIZES = {0: 0, 1: 0x800, 2: 0x2000, 3: 0x8000, 4: 0x20000, 5: 0x10000}


def _lo(v: int) -> int:
    return v & 0xFF


def _hi(v: int) -> int:
    return (v >> 8) & 0xFF


class Cartridge:
    """MBC1/MBC5 simplificado; suficiente para GBDK y homebrew tipico."""

    def __init__(self, rom: bytes):
        self.rom = bytes(rom)
        self.size = len(self.rom)
        self.banks = max(2, (self.size + 0x3FFF) // 0x4000)
        self.type = self.rom[0x147]
        self.ram_size = RAM_SIZES.get(self.rom[0x149], 0)
        self.ram = bytearray(self.ram_size or 0x2000)
        self.ram_enabled = False
        self.rom_bank = 1
        self.ram_bank = 0
        self.mode = 0

        if 0x19 <= self.type <= 0x1E:
            self.mbc = 5
        elif self.type in (0x01, 0x02, 0x03):
            self.mbc = 1
        else:
            self.mbc = 0

    def read(self, addr: int) -> int:
        if addr < 0x4000:
            return self.rom[addr]
        if addr < 0x8000:
            bank = self.rom_bank % self.banks
            off = bank * 0x4000 + (addr - 0x4000)
            return self.rom[off] if off < self.size else 0xFF
        if addr < 0xC000:
            if not self.ram_enabled or not self.ram_size:
                return 0xFF
            off = (self.ram_bank * 0x2000) + (addr - 0xA000)
            if self.mbc == 1 and self.mode == 1:
                off = ((self.ram_bank & 0x03) * 0x2000) + (addr - 0xA000)
            return self.ram[off % len(self.ram)]
        return 0xFF

    def write(self, addr: int, value: int) -> None:
        if addr < 0x2000:
            self.ram_enabled = (value & 0x0F) == 0x0A
            return
        if addr < 0x4000:
            if self.mbc == 5:
                self.rom_bank = (self.rom_bank & 0x100) | value
            elif self.mbc == 1:
                v = value & 0x1F
                self.rom_bank = (self.rom_bank & 0x60) | (v or 1)
            return
        if addr < 0x6000:
            if self.mbc == 5:
                if addr < 0x5000:
                    self.rom_bank = (self.rom_bank & 0xFF) | (((value & 0x01) << 8))
                else:
                    self.ram_bank = value & 0x0F
            elif self.mbc == 1:
                if addr < 0x4000:
                    self.rom_bank = (self.rom_bank & 0x1F) | ((value & 0x03) << 5)
                else:
                    self.ram_bank = value & 0x03
                    self.mode = (value >> 0) & 0x00  # se ajusta abajo
            return
        if addr < 0x8000:
            if self.mbc == 1:
                self.mode = value & 0x01
            return
        if 0xA000 <= addr < 0xC000:
            if not self.ram_enabled or not self.ram_size:
                return
            off = (self.ram_bank * 0x2000) + (addr - 0xA000)
            self.ram[off % len(self.ram)] = value


class GB:
    """Consola completa (CPU + PPU + memoria)."""

    def __init__(self, rom: bytes, cgb: bool = True):
        self.cart = Cartridge(rom)
        self.cgb = cgb

        self.vram = [bytearray(0x2000), bytearray(0x2000)]
        self.vbk = 0
        self.oam = bytearray(0xA0)
        self.hram = bytearray(0x7F)
        self.wram0 = bytearray(0x1000)
        self.wram = [bytearray(0x1000) for _ in range(8)]
        self.svbk = 0
        self.io = bytearray(0x80)
        self.ie = 0

        # Estado tras el boot ROM (para CGB: A = 0x11)
        self.a = 0x11 if cgb else 0x01
        self.f = FLAG_Z
        self.b = 0x00
        self.c = 0x00
        self.d = 0xFF
        self.e = 0x56
        self.h = 0x00
        self.l = 0x0D
        self.sp = 0xFFFE
        self.pc = 0x0100
        self.ime = False
        self.halted = False
        self.stopped = False

        self.cyc = 0
        self.total_cycles = 0
        self.double_speed = False
        self.div_counter = 0
        self.div = 0
        self.ly = 0
        self.line_cycles = 0
        self.frames = 0
        self.keys: set[str] = set()
        self.p1_select = 0x30
        self.hdma_src = 0
        self.hdma_dst = 0
        self.hdma_left = 0
        self.hblank_dma = False

        self.io[0x00] = 0xCF
        self.io[0x40] = 0x91
        self.io[0x47] = 0xFC
        self.io[0x48] = 0xFF
        self.io[0x49] = 0xFF
        self.io[0x4D] = 0x00  # KEY1

        # Paletas CGB: 8 paletas x 4 colores x 2 bytes
        self.pal_bg = bytearray(64)
        self.pal_obj = bytearray(64)
        self.bcps = 0
        self.ocps = 0

    # ---------------------------------------------------------------- bus --
    def read(self, addr: int) -> int:
        addr &= 0xFFFF
        if addr < 0x8000:
            return self.cart.read(addr)
        if addr < 0xA000:
            return self.vram[self.vbk][addr - 0x8000]
        if addr < 0xC000:
            return self.cart.read(addr)
        if addr < 0xD000:
            return self.wram0[addr - 0xC000]
        if addr < 0xE000:
            return self.wram[self.svbk or 1][addr - 0xD000]
        if addr < 0xFE00:
            return self.read(addr - 0x2000)
        if addr < 0xFEA0:
            return self.oam[addr - 0xFE00]
        if addr < 0xFF00:
            return 0x00
        if addr < 0xFF80:
            return self._read_io(addr - 0xFF00)
        if addr < 0xFFFF:
            return self.hram[addr - 0xFF80]
        return self.ie

    def write(self, addr: int, value: int) -> None:
        addr &= 0xFFFF
        value &= 0xFF
        if addr < 0x8000:
            self.cart.write(addr, value)
            return
        if addr < 0xA000:
            self.vram[self.vbk][addr - 0x8000] = value
            return
        if addr < 0xC000:
            self.cart.write(addr, value)
            return
        if addr < 0xD000:
            self.wram0[addr - 0xC000] = value
            return
        if addr < 0xE000:
            self.wram[self.svbk or 1][addr - 0xD000] = value
            return
        if addr < 0xFE00:
            self.write(addr - 0x2000, value)
            return
        if addr < 0xFEA0:
            self.oam[addr - 0xFE00] = value
            return
        if addr < 0xFF00:
            return
        if addr < 0xFF80:
            self._write_io(addr - 0xFF00, value)
            return
        if addr < 0xFFFF:
            self.hram[addr - 0xFF80] = value
            return
        self.ie = value

    def _read_io(self, reg: int) -> int:
        if reg == 0x00:
            return self._read_p1()
        if reg == 0x04:
            return self.div
        if reg == 0x44:
            return self.ly
        if reg == 0x4F:
            return 0xFE | self.vbk
        if reg == 0x4D:
            return (0x80 if self.double_speed else 0x00) | (self.io[0x4D] & 0x01)
        if reg == 0x55:
            return 0xFF if self.hdma_left == 0 else ((self.hdma_left // 0x10 - 1) & 0x7F)
        if reg == 0x68:
            return self.bcps
        if reg == 0x69:
            return self.pal_bg[self.bcps & 0x3F]
        if reg == 0x6A:
            return self.ocps
        if reg == 0x6B:
            return self.pal_obj[self.ocps & 0x3F]
        return self.io[reg]

    def _write_io(self, reg: int, value: int) -> None:
        if reg == 0x00:
            self.p1_select = value & 0x30
            self.io[0x00] = (value & 0xF0) | 0x0F
            return
        if reg == 0x04:
            self.div = 0
            self.div_counter = 0
            return
        if reg == 0x46:
            src = value << 8
            self.oam[:] = bytes(self.read(src + i) for i in range(0xA0))
            self.io[0x46] = value
            return
        if reg == 0x4F:
            self.vbk = value & 0x01
            return
        if reg == 0x4D:
            self.io[0x4D] = value & 0x01
            return
        if reg == 0x51:
            self.hdma_src = (self.hdma_src & 0x00FF) | (value << 8)
            return
        if reg == 0x52:
            self.hdma_src = (self.hdma_src & 0xFF00) | (value & 0xF0)
            return
        if reg == 0x53:
            self.hdma_dst = ((value & 0x1F) << 8) | (self.hdma_dst & 0x00FF)
            return
        if reg == 0x54:
            self.hdma_dst = (self.hdma_dst & 0x1F00) | (value & 0xF0)
            return
        if reg == 0x55:
            self._start_hdma(value)
            return
        if reg == 0x68:
            self.bcps = value & 0xBF
            return
        if reg == 0x69:
            self.pal_bg[self.bcps & 0x3F] = value
            if self.bcps & 0x80:
                self.bcps = 0x80 | ((self.bcps + 1) & 0x3F)
            return
        if reg == 0x6A:
            self.ocps = value & 0xBF
            return
        if reg == 0x6B:
            self.pal_obj[self.ocps & 0x3F] = value
            if self.ocps & 0x80:
                self.ocps = 0x80 | ((self.ocps + 1) & 0x3F)
            return
        if reg == 0x70:
            self.svbk = value & 0x07
            return
        self.io[reg] = value

    def _start_hdma(self, value: int) -> None:
        self.hdma_left = ((value & 0x7F) + 1) * 0x10
        self.hblank_dma = bool(value & 0x80)
        if not self.hblank_dma:
            self._hdma_block(self.hdma_left)
            self.hdma_left = 0

    def _hdma_block(self, count: int) -> None:
        src = self.hdma_src & 0xFFF0
        dst = 0x8000 | (self.hdma_dst & 0x1FF0)
        for i in range(0, count, 0x10):
            for j in range(0x10):
                if dst + i + j < 0xA000:
                    self.vram[self.vbk][dst + i + j - 0x8000] = self.read(src + i + j)

    def _read_p1(self) -> int:
        v = 0xC0 | self.p1_select | 0x0F
        if not (self.p1_select & 0x10):
            for name in ("right", "left", "up", "down"):
                if name in self.keys:
                    v &= ~KEY_BITS[name][1] & 0xFF
        if not (self.p1_select & 0x20):
            for name in ("a", "b", "select", "start"):
                if name in self.keys:
                    v &= ~KEY_BITS[name][1] & 0xFF
        return v

    # ---------------------------------------------------------------- PPU --
    def _tick(self, cycles: int) -> None:
        self.total_cycles += cycles
        self.cyc = cycles
        self.div_counter += cycles
        while self.div_counter >= 256:
            self.div_counter -= 256
            self.div = (self.div + 1) & 0xFF

        self.line_cycles += cycles
        while self.line_cycles >= 456:
            self.line_cycles -= 456
            self._end_line()

    def _end_line(self) -> None:
        self.ly += 1
        if self.ly == 144:
            self.io[0x0F] |= 0x01
            return
        if self.ly >= 154:
            self.ly = 0
            self.frames += 1
            return
        if self.ly < 144 and self.hdma_left:
            self._hdma_block(0x10)
            self.hdma_left -= 0x10

    # ---------------------------------------------------------------- CPU --
    def set_keys(self, names) -> None:
        self.keys = {n.lower() for n in names}

    def run_frames(self, count: int, max_steps: int = 40_000_000) -> None:
        target = self.frames + count
        steps = 0
        while self.frames < target and steps < max_steps:
            self.step()
            steps += 1

    def step(self) -> int:
        pending = self.ie & self.io[0x0F] & 0x1F
        if self.halted:
            if pending:
                self.halted = False
            else:
                self._tick(4)
                return 4
        if self.ime and pending:
            self._dispatch(pending)
        else:
            self.cyc = 0
            self._exec()
        self._tick(self.cyc)
        return self.cyc

    def _dispatch(self, pending: int) -> None:
        self.cyc = 20
        self.ime = False
        for i in range(5):
            if pending & (1 << i):
                self.io[0x0F] &= ~(1 << i) & 0xFF
                self._push(self.pc)
                self.pc = 0x40 + 8 * i
                return

    # helpers de registros ------------------------------------------------
    def _get_r(self, idx: int) -> int:
        if idx == 0:
            return self.b
        if idx == 1:
            return self.c
        if idx == 2:
            return self.d
        if idx == 3:
            return self.e
        if idx == 4:
            return self.h
        if idx == 5:
            return self.l
        if idx == 6:
            return self.read((self.h << 8) | self.l)
        return self.a

    def _set_r(self, idx: int, v: int) -> None:
        v &= 0xFF
        if idx == 0:
            self.b = v
        elif idx == 1:
            self.c = v
        elif idx == 2:
            self.d = v
        elif idx == 3:
            self.e = v
        elif idx == 4:
            self.h = v
        elif idx == 5:
            self.l = v
        elif idx == 6:
            self.write((self.h << 8) | self.l, v)
        else:
            self.a = v

    def _hl(self) -> int:
        return (self.h << 8) | self.l

    def _set_hl(self, v: int) -> None:
        self.h = _hi(v)
        self.l = _lo(v)

    def _push(self, v: int) -> None:
        self.sp = (self.sp - 2) & 0xFFFF
        self.write(self.sp, _lo(v))
        self.write(self.sp + 1, _hi(v))

    def _pop(self) -> int:
        lo = self.read(self.sp)
        hi = self.read(self.sp + 1)
        self.sp = (self.sp + 2) & 0xFFFF
        return (hi << 8) | lo

    def _fetch(self) -> int:
        v = self.read(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        return v

    def _fetch16(self) -> int:
        lo = self._fetch()
        return (self._fetch() << 8) | lo

    # ALU ----------------------------------------------------------------
    def _set_flags(self, z: int, n: int, h: int, c: int) -> None:
        self.f = (z << 7) | (n << 6) | (h << 5) | (c << 4)

    def _alu(self, op: int, v: int) -> None:
        a = self.a
        cy = 1 if self.f & FLAG_C else 0
        if op == 0:  # ADD
            res = a + v
            self.a = res & 0xFF
            self._set_flags(int((res & 0xFF) == 0), 0, int((a & 0xF) + (v & 0xF) > 0xF), int(res > 0xFF))
        elif op == 1:  # ADC
            res = a + v + cy
            self.a = res & 0xFF
            self._set_flags(
                int((res & 0xFF) == 0), 0, int((a & 0xF) + (v & 0xF) + cy > 0xF), int(res > 0xFF)
            )
        elif op == 2:  # SUB
            res = a - v
            self._set_flags(int((res & 0xFF) == 0), 1, int((a & 0xF) < (v & 0xF)), int(a < v))
            self.a = res & 0xFF
        elif op == 3:  # SBC
            res = a - v - cy
            self._set_flags(
                int((res & 0xFF) == 0), 1, int((a & 0xF) < (v & 0xF) + cy), int(a < v + cy)
            )
            self.a = res & 0xFF
        elif op == 4:  # AND
            self.a = a & v
            self._set_flags(int(self.a == 0), 0, 1, 0)
        elif op == 5:  # XOR
            self.a = a ^ v
            self._set_flags(int(self.a == 0), 0, 0, 0)
        elif op == 6:  # OR
            self.a = a | v
            self._set_flags(int(self.a == 0), 0, 0, 0)
        else:  # CP
            res = a - v
            self._set_flags(int((res & 0xFF) == 0), 1, int((a & 0xF) < (v & 0xF)), int(a < v))

    def _cond(self, idx: int) -> bool:
        if idx == 0:
            return not (self.f & FLAG_Z)
        if idx == 1:
            return bool(self.f & FLAG_Z)
        if idx == 2:
            return not (self.f & FLAG_C)
        return bool(self.f & FLAG_C)

    def _inc8(self, v: int) -> int:
        r = (v + 1) & 0xFF
        self._set_flags(int(r == 0), 0, int((v & 0xF) == 0xF), 1 if self.f & FLAG_C else 0)
        return r

    def _dec8(self, v: int) -> int:
        r = (v - 1) & 0xFF
        self._set_flags(int(r == 0), 1, int((v & 0xF) == 0), 1 if self.f & FLAG_C else 0)
        return r

    def _add_hl(self, v: int) -> None:
        hl = self._hl()
        res = hl + v
        self._set_flags(
            1 if self.f & FLAG_Z else 0, 0,
            int((hl & 0xFFF) + (v & 0xFFF) > 0xFFF), int(res > 0xFFFF),
        )
        self._set_hl(res & 0xFFFF)

    def _add_sp_e(self, e: int) -> int:
        sp = self.sp
        offset = e - 256 if e > 127 else e
        self._set_flags(0, 0, int((sp & 0xF) + (offset & 0xF) > 0xF), int((sp & 0xFF) + (offset & 0xFF) > 0xFF))
        return (sp + offset) & 0xFFFF

    def _daa(self) -> None:
        a = self.a
        if not (self.f & FLAG_N):
            if (self.f & FLAG_C) or a > 0x99:
                a += 0x60
                self.f |= FLAG_C
            if (self.f & FLAG_H) or (a & 0x0F) > 0x09:
                a += 0x06
        else:
            if self.f & FLAG_C:
                a -= 0x60
            if self.f & FLAG_H:
                a -= 0x06
        a &= 0xFF
        self.a = a
        self.f &= FLAG_N | FLAG_C
        if a == 0:
            self.f |= FLAG_Z

    def _exec(self) -> None:
        self.cyc = 4
        op = self._fetch()
        x = op >> 6
        y = (op >> 3) & 7
        z = op & 7
        p = y >> 1
        q = y & 1

        if x == 0:
            if z == 0:
                if y == 0:  # NOP
                    return
                if y == 1:  # LD (nn),SP
                    addr = self._fetch16()
                    self.cyc += 12
                    self.write(addr, _lo(self.sp))
                    self.write(addr + 1, _hi(self.sp))
                    return
                if y == 2:  # STOP
                    self._stop()
                    return
                if y == 3:  # JR e
                    e = self._fetch()
                    self.cyc += 8
                    self.pc = (self.pc + (e - 256 if e > 127 else e)) & 0xFFFF
                    return
                e = self._fetch()
                if self._cond(y - 4):
                    self.cyc += 8
                    self.pc = (self.pc + (e - 256 if e > 127 else e)) & 0xFFFF
                return
            if z == 1:
                if q == 0:  # LD rp,nn
                    v = self._fetch16()
                    self.cyc += 8
                    if p == 0:
                        self.b, self.c = _hi(v), _lo(v)
                    elif p == 1:
                        self.d, self.e = _hi(v), _lo(v)
                    elif p == 2:
                        self._set_hl(v)
                    else:
                        self.sp = v
                    return
                self.cyc += 4
                self._add_hl(self._rp(p))
                return
            if z == 2:
                # y par = store, y impar = load (BC, DE, HL+, HL-)
                idx = y >> 1
                self.cyc += 4
                if y % 2 == 0:
                    if idx == 0:
                        self.write((self.b << 8) | self.c, self.a)
                    elif idx == 1:
                        self.write((self.d << 8) | self.e, self.a)
                    elif idx == 2:
                        self.write(self._hl(), self.a)
                        self._set_hl((self._hl() + 1) & 0xFFFF)
                    else:
                        self.write(self._hl(), self.a)
                        self._set_hl((self._hl() - 1) & 0xFFFF)
                else:
                    if idx == 0:
                        self.a = self.read((self.b << 8) | self.c)
                    elif idx == 1:
                        self.a = self.read((self.d << 8) | self.e)
                    elif idx == 2:
                        self.a = self.read(self._hl())
                        self._set_hl((self._hl() + 1) & 0xFFFF)
                    else:
                        self.a = self.read(self._hl())
                        self._set_hl((self._hl() - 1) & 0xFFFF)
                return
            if z == 3:
                self.cyc += 4
                v = self._rp(p)
                if q == 0:
                    v = (v + 1) & 0xFFFF
                else:
                    v = (v - 1) & 0xFFFF
                self._set_rp(p, v)
                return
            if z == 4:
                self.cyc += 4 if y != 6 else 8
                self._set_r(y, self._inc8(self._get_r(y)))
                return
            if z == 5:
                self.cyc += 4 if y != 6 else 8
                self._set_r(y, self._dec8(self._get_r(y)))
                return
            if z == 6:
                self.cyc += 4 if y != 6 else 8
                self._set_r(y, self._fetch())
                return
            # z == 7
            if y == 0:  # RLCA
                c = (self.a >> 7) & 1
                self.a = ((self.a << 1) | c) & 0xFF
                self._set_flags(0, 0, 0, c)
            elif y == 1:  # RRCA
                c = self.a & 1
                self.a = ((self.a >> 1) | (c << 7)) & 0xFF
                self._set_flags(0, 0, 0, c)
            elif y == 2:  # RLA
                c = (self.a >> 7) & 1
                self.a = ((self.a << 1) | (1 if self.f & FLAG_C else 0)) & 0xFF
                self._set_flags(0, 0, 0, c)
            elif y == 3:  # RRA
                c = self.a & 1
                self.a = ((self.a >> 1) | (0x80 if self.f & FLAG_C else 0)) & 0xFF
                self._set_flags(0, 0, 0, c)
            elif y == 4:  # DAA
                self._daa()
            elif y == 5:  # CPL
                self.a ^= 0xFF
                self.f |= FLAG_N | FLAG_H
            elif y == 6:  # SCF
                self.f = (self.f & FLAG_Z) | FLAG_C
            else:  # CCF
                self.f = (self.f & FLAG_Z) | ((1 - (1 if self.f & FLAG_C else 0)) << 4)
            return

        if x == 1:
            if y == 6 and z == 6:  # HALT
                self.halted = True
                return
            self.cyc += 4 if (y == 6 or z == 6) else 0
            self._set_r(y, self._get_r(z))
            return

        if x == 2:
            self.cyc += 4 if z == 6 else 0
            self._alu(y, self._get_r(z))
            return

        # x == 3
        if z == 0:
            if y < 4:
                if self._cond(y):
                    self.cyc += 12
                    self.pc = self._pop()
                else:
                    self.cyc += 4
                return
            if y == 4:  # LDH (n),A
                self.write(0xFF00 | self._fetch(), self.a)
                self.cyc += 8
                return
            if y == 5:  # ADD SP,e
                self.sp = self._add_sp_e(self._fetch())
                self.cyc += 12
                return
            if y == 6:  # LDH A,(n)
                self.a = self.read(0xFF00 | self._fetch())
                self.cyc += 8
                return
            self._set_hl(self._add_sp_e(self._fetch()))
            self.cyc += 8
            return
        if z == 1:
            if q == 0:
                v = self._pop()
                if p == 3:
                    self.a = _hi(v)
                    self.f = _lo(v) & 0xF0
                else:
                    self._set_rp(p, v)
                self.cyc += 8
                return
            if y == 1:  # RET
                self.pc = self._pop()
                self.cyc += 12
                return
            if y == 3:  # RETI
                self.pc = self._pop()
                self.ime = True
                self.cyc += 12
                return
            if y == 5:  # JP HL
                self.pc = self._hl()
                self.cyc += 4
                return
            self.sp = self._hl()
            self.cyc += 4
            return
        if z == 2:
            if y < 4:
                addr = self._fetch16()
                if self._cond(y):
                    self.pc = addr
                    self.cyc += 12
                else:
                    self.cyc += 8
                return
            if y == 4:  # LD (C),A
                self.write(0xFF00 | self.c, self.a)
            elif y == 5:  # LD (nn),A
                self.write(self._fetch16(), self.a)
                self.cyc += 12
                return
            elif y == 6:  # LD A,(C)
                self.a = self.read(0xFF00 | self.c)
            else:  # LD A,(nn)
                self.a = self.read(self._fetch16())
                self.cyc += 12
                return
            self.cyc += 4
            return
        if z == 3:
            if y == 0:  # JP nn
                self.pc = self._fetch16()
                self.cyc += 12
            elif y == 1:  # CB
                self._cb()
            elif y == 6:  # DI
                self.ime = False
                self.cyc += 0
            elif y == 7:  # EI
                self.ime = True
            else:
                raise RuntimeError(f"opcode no implementado 0x{op:02X} en 0x{self.pc - 1:04X}")
            return
        if z == 4:
            if y < 4:
                addr = self._fetch16()
                if self._cond(y):
                    self.cyc += 12
                    self._push(self.pc)
                    self.pc = addr
                else:
                    self.cyc += 8
                return
            raise RuntimeError(f"opcode no implementado 0x{op:02X} en 0x{self.pc - 1:04X}")
        if z == 5:
            if q == 0:
                self.cyc += 12
                if p == 3:  # PUSH AF: no es un par de proposito general
                    self._push((self.a << 8) | self.f)
                else:
                    self._push(self._rp(p))
                return
            if y == 1:  # CALL nn
                addr = self._fetch16()
                self.cyc += 20
                self._push(self.pc)
                self.pc = addr
                return
            raise RuntimeError(f"opcode no implementado 0x{op:02X} en 0x{self.pc - 1:04X}")
        if z == 6:
            self.alu_imm = self._fetch()
            self.cyc += 4
            self._alu(y, self.alu_imm)
            return
        # z == 7: RST
        self.cyc += 12
        self._push(self.pc)
        self.pc = y * 8

    def _rp(self, idx: int) -> int:
        if idx == 0:
            return (self.b << 8) | self.c
        if idx == 1:
            return (self.d << 8) | self.e
        if idx == 2:
            return self._hl()
        return self.sp

    def _set_rp(self, idx: int, v: int) -> None:
        if idx == 0:
            self.b, self.c = _hi(v), _lo(v)
        elif idx == 1:
            self.d, self.e = _hi(v), _lo(v)
        elif idx == 2:
            self._set_hl(v)
        else:
            self.sp = v

    def _cb(self) -> None:
        op = self._fetch()
        x = op >> 6
        y = (op >> 3) & 7
        z = op & 7
        v = self._get_r(z)
        if z == 6:
            self.cyc += 8
        else:
            self.cyc += 4

        if x == 0:
            if y == 0:  # RLC
                c = (v >> 7) & 1
                v = ((v << 1) | c) & 0xFF
            elif y == 1:  # RRC
                c = v & 1
                v = ((v >> 1) | (c << 7)) & 0xFF
            elif y == 2:  # RL
                c = (v >> 7) & 1
                v = ((v << 1) | (1 if self.f & FLAG_C else 0)) & 0xFF
            elif y == 3:  # RR
                c = v & 1
                v = ((v >> 1) | (0x80 if self.f & FLAG_C else 0)) & 0xFF
            elif y == 4:  # SLA
                c = (v >> 7) & 1
                v = (v << 1) & 0xFF
            elif y == 5:  # SRA
                c = v & 1
                v = ((v >> 1) | (v & 0x80)) & 0xFF
            elif y == 6:  # SWAP
                c = 0
                v = ((v << 4) | (v >> 4)) & 0xFF
            else:  # SRL
                c = v & 1
                v = (v >> 1) & 0xFF
            self._set_r(z, v)
            self._set_flags(int(v == 0), 0, 0, c)
            return
        if x == 1:  # BIT
            self.f = (self.f & FLAG_C) | FLAG_H
            if not (v >> y) & 1:
                self.f |= FLAG_Z
            return
        bit = 1 << y
        if x == 2:
            v &= ~bit & 0xFF
        else:
            v |= bit
        self._set_r(z, v)

    def _stop(self) -> None:
        armed = self.io[0x4D] & 0x01
        if armed:
            self.double_speed = not self.double_speed
            self.io[0x4D] = 0x00
        self.cyc += 8200

    # ------------------------------------------------------------ render --
    def palette_rgb(self, palette: int, index: int):
        """Color RGB visible de una paleta CGB (0-7 BG, 8-15 OBJ)."""
        if not self.cgb:
            shades = [(255, 255, 255), (170, 170, 170), (85, 85, 85), (0, 0, 0)]
            return shades[index & 3]
        return self._pal_get(0 if palette < 8 else 1, palette & 7, index)

    # Las paletas CGB se emulan guardando los bytes escritos en BCPS/BCPD.
    def _pal_get(self, which: int, palette: int, index: int):
        store = self.pal_bg if which == 0 else self.pal_obj
        off = (palette * 4 + index) * 2
        lo = store[off]
        hi = store[off + 1]
        c = lo | (hi << 8)
        r = (c & 0x1F) << 3
        g = ((c >> 5) & 0x1F) << 3
        b = ((c >> 10) & 0x1F) << 3
        return (r | (r >> 5), g | (g >> 5), b | (b >> 5))

    def render(self):
        """Devuelve una lista de 144 filas de 160 tuplas (r, g, b)."""
        lcdc = self.io[0x40]
        if not (lcdc & 0x80):
            return [[(0, 0, 0)] * 160 for _ in range(144)]

        map_base = 0x1C00 if (lcdc & 0x08) else 0x1800
        data_base = 0x0000 if (lcdc & 0x10) else 0x0800
        scx = self.io[0x43]
        scy = self.io[0x42]
        vram0 = self.vram[0]
        vram1 = self.vram[1]

        bg_index = [[0] * 160 for _ in range(144)]
        pixels = [[(0, 0, 0)] * 160 for _ in range(144)]

        for y in range(144):
            map_y = (y + scy) & 0xFF
            row = (map_y >> 3) * 32
            py = map_y & 7
            for x in range(160):
                map_x = (x + scx) & 0xFF
                cell = row + (map_x >> 3)
                tile = vram0[map_base + cell]
                attr = vram1[map_base + cell] if self.cgb else 0
                bank = (attr >> 3) & 1
                px = map_x & 7
                if attr & 0x20:
                    px = 7 - px
                if attr & 0x40:
                    sy = 7 - py
                else:
                    sy = py
                if lcdc & 0x10:
                    addr = tile * 16 + sy * 2
                elif tile < 128:
                    addr = 0x1000 + tile * 16 + sy * 2
                else:
                    addr = tile * 16 - 0x800 + sy * 2
                addr &= 0x1FFF
                lo = self.vram[bank][addr]
                hi = self.vram[bank][addr + 1]
                idx = ((hi >> (7 - px)) & 1) << 1 | ((lo >> (7 - px)) & 1)
                bg_index[y][x] = idx
                if self.cgb:
                    pixels[y][x] = self._pal_get(0, attr & 0x07, idx)
                else:
                    shade = (self.io[0x47] >> (idx * 2)) & 3
                    pixels[y][x] = [(255, 255, 255), (170, 170, 170), (85, 85, 85), (0, 0, 0)][shade]

        sprite_order = list(range(40))
        tall = bool(lcdc & 0x04)
        height = 16 if tall else 8
        for slot in sprite_order:
            sy = self.oam[slot * 4]
            sx = self.oam[slot * 4 + 1]
            tile = self.oam[slot * 4 + 2]
            attr = self.oam[slot * 4 + 3]
            if tall:
                tile &= 0xFE
            if sy == 0 or sy >= 160 or sx == 0 or sx >= 168:
                continue
            top = sy - 16
            left = sx - 8
            bank = (attr >> 3) & 1
            for dy in range(height):
                py = top + dy
                if py < 0 or py > 143:
                    continue
                yy = (height - 1 - dy) if attr & 0x40 else dy
                for dx in range(8):
                    px = left + dx
                    if px < 0 or px > 159:
                        continue
                    xx = 7 - dx if attr & 0x20 else dx
                    addr = ((tile + (yy >> 3)) * 16 + (yy & 7) * 2) & 0x1FFF
                    lo = self.vram[bank][addr]
                    hi = self.vram[bank][addr + 1]
                    idx = ((hi >> (7 - xx)) & 1) << 1 | ((lo >> (7 - xx)) & 1)
                    if idx == 0:
                        continue
                    if attr & 0x80 and bg_index[py][px] != 0:
                        continue
                    if self.cgb:
                        pixels[py][px] = self._pal_get(1, attr & 0x07, idx)
                    else:
                        shade = (self.io[0x48 + ((attr >> 4) & 1)] >> (idx * 2)) & 3
                        pixels[py][px] = [(255, 255, 255), (170, 170, 170), (85, 85, 85), (0, 0, 0)][shade]
        return pixels

    # utilidades de inspeccion -------------------------------------------
    def bg_tile(self, x: int, y: int) -> int:
        map_base = 0x1800 if not (self.io[0x40] & 0x08) else 0x1C00
        return self.vram[0][map_base + (y * 32) + x]

    def bg_attr(self, x: int, y: int) -> int:
        map_base = 0x1800 if not (self.io[0x40] & 0x08) else 0x1C00
        return self.vram[1][map_base + (y * 32) + x]

    def sprites(self):
        out = []
        for i in range(40):
            y, x, tile, attr = self.oam[i * 4 : i * 4 + 4]
            if y == 0:
                continue
            out.append({"slot": i, "x": x - 8, "y": y - 16, "tile": tile, "attr": attr})
        return out


def write_png(path: str, pixels) -> None:
    height = len(pixels)
    width = len(pixels[0])
    raw = bytearray()
    for row in pixels:
        raw.append(0)
        for r, g, b in row:
            raw += bytes((r, g, b))
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += chunk(b"IEND", b"")
    Path(path).write_bytes(png)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Emulador SM83 minimo para pruebas de humo.")
    ap.add_argument("rom")
    ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--screenshot")
    ap.add_argument("--press", default="", help="botones separados por comas, p.ej. start,a")
    ap.add_argument("--dmg", action="store_true", help="arrancar en modo DMG")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    rom = Path(args.rom).read_bytes()
    gb = GB(rom, cgb=not args.dmg)
    if args.press:
        gb.set_keys([k for k in args.press.split(",") if k])

    gb.run_frames(args.frames)

    sprites = gb.sprites()
    report = {
        "frames": gb.frames,
        "pc": gb.pc,
        "ly": gb.ly,
        "double_speed": gb.double_speed,
        "bg_row0": [gb.bg_tile(x, 0) for x in range(20)],
        "sprites": sprites,
        "screenshot": None,
    }
    if args.screenshot:
        write_png(args.screenshot, gb.render())
        report["screenshot"] = str(Path(args.screenshot).resolve())

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"frames={gb.frames} pc=0x{gb.pc:04X} ly={gb.ly} double={gb.double_speed}")
        print("fila 0:", " ".join(f"{t:02X}" for t in report["bg_row0"]))
        print(f"sprites activos: {len(sprites)}")
        for s in sprites:
            print(f"  slot {s['slot']:2d} x={s['x']:3d} y={s['y']:3d} tile={s['tile']:3d} attr=0x{s['attr']:02X}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
