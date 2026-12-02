;--------------------------------------------------------
; File Created by SDCC : free open source ISO C Compiler
; Version 4.5.1 #15267 (MINGW64)
;--------------------------------------------------------
	.module hud
	
;--------------------------------------------------------
; Public variables in this module
;--------------------------------------------------------
	.globl _field_next
	.globl _field_mini
	.globl _memset
	.globl _hud_dirty
	.globl _hud_init
	.globl _hud_flush
	.globl _put_tile
	.globl _put_row
	.globl _screen_forget
	.globl _screen_fill
	.globl _text_at
	.globl _number_at
	.globl _field_band
	.globl _hud_layout
	.globl _hud_paint
;--------------------------------------------------------
; special function registers
;--------------------------------------------------------
	.area _HRAM
;--------------------------------------------------------
; ram data
;--------------------------------------------------------
	.area _DATA
_tile_raw:
	.ds 592
_attr_raw:
	.ds 592
_map_tile:
	.ds 2
_map_attr:
	.ds 2
;--------------------------------------------------------
; ram data
;--------------------------------------------------------
	.area _INITIALIZED
_hud_dirty::
	.ds 1
_row_pending:
	.ds 4
;--------------------------------------------------------
; absolute external ram data
;--------------------------------------------------------
	.area _DABS (ABS)
;--------------------------------------------------------
; global & static initialisations
;--------------------------------------------------------
	.area _HOME
	.area _GSINIT
	.area _GSFINAL
	.area _GSINIT
;--------------------------------------------------------
; Home
;--------------------------------------------------------
	.area _HOME
	.area _HOME
;--------------------------------------------------------
; code
;--------------------------------------------------------
	.area _CODE
;src\hud.c:39: void hud_init(void) {
;	---------------------------------
; Function hud_init
; ---------------------------------
_hud_init::
;src\hud.c:40: map_tile = (uint8_t *)(((uint16_t)tile_raw + 15u) & 0xFFF0u);
	ld	bc, #_tile_raw+0
	ld	hl, #0x000f
	add	hl, bc
	ld	c, h
	ld	a, l
	and	a, #0xf0
	ld	hl, #_map_tile
	ld	(hl+), a
	ld	(hl), c
;src\hud.c:41: map_attr = (uint8_t *)(((uint16_t)attr_raw + 15u) & 0xFFF0u);
	ld	bc, #_attr_raw+0
	ld	hl, #0x000f
	add	hl, bc
	ld	c, h
	ld	a, l
	and	a, #0xf0
	ld	hl, #_map_attr
	ld	(hl+), a
	ld	(hl), c
;src\hud.c:42: memset(map_tile, 0, MAP_BYTES);
	ld	a, (_map_tile)
	ld	hl, #_map_tile + 1
	ld	b, (hl)
	ld	de, #0x0240
	push	de
	ld	de, #0x0000
	push	de
	ld	c, a
	push	bc
	call	_memset
	add	sp, #6
;src\hud.c:43: memset(map_attr, 0, MAP_BYTES);
	ld	a, (_map_attr)
	ld	hl, #_map_attr + 1
	ld	b, (hl)
	ld	de, #0x0240
	push	de
	ld	de, #0x0000
	push	de
	ld	c, a
	push	bc
	call	_memset
	add	sp, #6
;src\hud.c:44: row_pending = 0x3FFFFul;
	ld	hl, #_row_pending
	ld	a,#0xff
	ld	(hl+),a
	ld	(hl+), a
	ld	a, #0x03
	ld	(hl+), a
	xor	a, a
	ld	(hl), a
;src\hud.c:45: hud_dirty = 1;
	ld	hl, #_hud_dirty
	ld	(hl), #0x01
;src\hud.c:46: }
	ret
;src\hud.c:54: static void gdma_copy(uint16_t dst, const uint8_t *src, uint16_t len) {
;	---------------------------------
; Function gdma_copy
; ---------------------------------
_gdma_copy:
;src\hud.c:55: HDMA1_REG = (uint8_t)((uint16_t)src >> 8);
	ld	a, b
	ldh	(_HDMA1_REG + 0), a
;src\hud.c:56: HDMA2_REG = (uint8_t)((uint16_t)src & 0xF0u);
	ld	a, c
	and	a, #0xf0
	ldh	(_HDMA2_REG + 0), a
;src\hud.c:57: HDMA3_REG = (uint8_t)(0x80u | ((dst >> 8) & 0x1Fu));
	ld	a, d
	and	a, #0x1f
	or	a, #0x80
	ldh	(_HDMA3_REG + 0), a
;src\hud.c:58: HDMA4_REG = (uint8_t)(dst & 0xF0u);
	ld	a, e
	and	a, #0xf0
	ldh	(_HDMA4_REG + 0), a
;src\hud.c:59: HDMA5_REG = (uint8_t)((len >> 4) - 1u);
	ldhl	sp,#2
	ld	a, (hl+)
	ld	c, a
	ld	b, (hl)
	srl	b
	rr	c
	srl	b
	rr	c
	srl	b
	rr	c
	srl	b
	rr	c
	ld	a, c
	dec	a
	ldh	(_HDMA5_REG + 0), a
;src\hud.c:60: }
	pop	hl
	pop	af
	jp	(hl)
;src\hud.c:67: void hud_flush(void) {
;	---------------------------------
; Function hud_flush
; ---------------------------------
_hud_flush::
	add	sp, #-10
;src\hud.c:72: for (y = 0; y < MAP_ROWS && done < ROWS_PER_FLUSH; y++) {
	ldhl	sp,	#8
	xor	a, a
	ld	(hl+), a
	ld	(hl), a
00107$:
	ldhl	sp,	#9
	ld	a, (hl)
	sub	a, #0x12
	jp	NC, 00104$
	dec	hl
	ld	a, (hl)
	sub	a, #0x04
	jp	NC, 00104$
;src\hud.c:73: if (!(row_pending & ((uint32_t)1 << y))) {
	inc	hl
	ld	a, (hl)
	push	af
	ldhl	sp,	#2
	ld	a, #0x01
	ld	(hl+), a
	xor	a, a
	ld	(hl+), a
	ld	(hl+), a
	ld	(hl), a
	pop	af
	inc	a
	jr	00149$
00148$:
	ldhl	sp,	#0
	sla	(hl)
	inc	hl
	rl	(hl)
	inc	hl
	rl	(hl)
	inc	hl
	rl	(hl)
00149$:
	dec	a
	jr	NZ,00148$
	ld	a, (#_row_pending)
	ldhl	sp,	#0
	and	a, (hl)
	ldhl	sp,	#4
	ld	(hl), a
	ld	a, (#_row_pending + 1)
	ldhl	sp,	#1
	and	a, (hl)
	ldhl	sp,	#5
	ld	(hl), a
	ld	a, (#_row_pending + 2)
	ldhl	sp,	#2
	and	a, (hl)
	ldhl	sp,	#6
	ld	(hl), a
	ld	a, (#_row_pending + 3)
	ldhl	sp,	#3
	and	a, (hl)
	ldhl	sp,	#7
	ld	(hl), a
	ld	a, (hl-)
	or	a, (hl)
	dec	hl
	or	a, (hl)
	dec	hl
	or	a, (hl)
	jr	Z, 00103$
;src\hud.c:76: row_pending &= (uint32_t)~((uint32_t)1 << y);
	ldhl	sp,	#0
	ld	a, (hl+)
	cpl
	ld	c, a
	ld	a, (hl+)
	cpl
	ld	b, a
	ld	a, (hl+)
	cpl
	ld	e, a
	ld	a, (hl)
	cpl
	ld	d, a
	ld	hl, #_row_pending
	ld	a, (hl)
	and	a, c
	ld	(hl+), a
	ld	a, (hl)
	and	a, b
	ld	(hl+), a
	ld	a, (hl)
	and	a, e
	ld	(hl+), a
	ld	a, (hl)
	and	a, d
	ld	(hl), a
;src\hud.c:77: done++;
	ldhl	sp,	#8
	inc	(hl)
;src\hud.c:78: off = (uint16_t)y * MAP_STRIDE;
	inc	hl
	ld	c, (hl)
	xor	a, a
	sla	c
	adc	a, a
	sla	c
	adc	a, a
	sla	c
	adc	a, a
	sla	c
	adc	a, a
	sla	c
	adc	a, a
	ldhl	sp,	#6
	ld	(hl), c
	inc	hl
;src\hud.c:79: VBK_REG = VBK_TILES;
;src\hud.c:80: gdma_copy((uint16_t)(0x9800u + off), map_tile + off, MAP_STRIDE);
	ld	(hl-), a
	xor	a, a
	ldh	(_VBK_REG + 0), a
	ld	a, (hl+)
	ld	e, a
	ld	d, (hl)
	ld	hl, #_map_tile
	ld	a,	(hl+)
	ld	h, (hl)
	ld	l, a
	add	hl, de
	ld	c, l
	ld	b, h
	ldhl	sp,	#6
	ld	a, (hl+)
	ld	d, (hl)
	ld	e, a
	ld	a, d
	add	a, #0x98
	ld	d, a
	push	de
	ld	hl, #0x0020
	push	hl
	call	_gdma_copy
	pop	de
;src\hud.c:81: VBK_REG = VBK_ATTRIBUTES;
	ld	a, #0x01
	ldh	(_VBK_REG + 0), a
;src\hud.c:82: gdma_copy((uint16_t)(0x9800u + off), map_attr + off, MAP_STRIDE);
	push	de
	ldhl	sp,#8
	ld	a, (hl+)
	ld	e, a
	ld	d, (hl)
	ld	hl, #_map_attr
	ld	a,	(hl+)
	ld	h, (hl)
	ld	l, a
	add	hl, de
	pop	de
	ld	c, l
	ld	b, h
	ld	hl, #0x0020
	push	hl
	call	_gdma_copy
00103$:
;src\hud.c:72: for (y = 0; y < MAP_ROWS && done < ROWS_PER_FLUSH; y++) {
	ldhl	sp,	#9
	inc	(hl)
	jp	00107$
00104$:
;src\hud.c:84: VBK_REG = VBK_TILES;
	xor	a, a
	ldh	(_VBK_REG + 0), a
;src\hud.c:85: hud_dirty = (row_pending != 0ul) ? 1 : 0;
	ld	hl, #_row_pending + 3
	ld	a, (hl-)
	or	a, (hl)
	dec	hl
	or	a, (hl)
	dec	hl
	or	a, (hl)
	ld	a, #0x01
	jr	NZ, 00111$
	xor	a, a
00111$:
	ld	(#_hud_dirty),a
;src\hud.c:86: }
	add	sp, #10
	ret
;src\hud.c:88: void put_tile(uint8_t x, uint8_t y, uint8_t tile, uint8_t pal) {
;	---------------------------------
; Function put_tile
; ---------------------------------
_put_tile::
	add	sp, #-3
	ld	c, a
	ldhl	sp,	#2
	ld	(hl), e
;src\hud.c:91: if (x >= SCREEN_COLS || y >= SCREEN_ROWS) {
	ld	a, c
	sub	a, #0x14
	jr	NC, 00107$
	ld	a, (hl)
	sub	a, #0x12
;src\hud.c:92: return;
	jr	NC, 00107$
;src\hud.c:94: i = (uint16_t)y * MAP_STRIDE + x;
	ldhl	sp,	#2
	ld	b, (hl)
	xor	a, a
	ld	l, b
	ld	h, a
	add	hl, hl
	add	hl, hl
	add	hl, hl
	add	hl, hl
	add	hl, hl
	ld	b, #0x00
	add	hl, bc
	ld	c, l
	ld	b, h
	inc	sp
	inc	sp
;src\hud.c:95: if (map_tile[i] == tile && map_attr[i] == pal) {
	ld	e, c
	ld	d, b
	push	de
	ld	hl, #_map_tile
	ld	a,	(hl+)
	ld	h, (hl)
	ld	l, a
	add	hl, de
	ld	c, l
	ld	b, h
	ld	a, (bc)
	ld	e, a
	ldhl	sp,	#5
	ld	a, (hl)
	sub	a, e
	jr	NZ, 00105$
	pop	de
	push	de
	ld	hl, #_map_attr
	ld	a,	(hl+)
	ld	h, (hl)
	ld	l, a
	add	hl, de
	ld	e, l
	ld	d, h
	ld	a, (de)
	ld	e, a
	ldhl	sp,	#6
	ld	a, (hl)
	sub	a, e
	jr	Z, 00107$
;src\hud.c:96: return;
00105$:
;src\hud.c:98: map_tile[i] = tile;
	ldhl	sp,	#5
	ld	a, (hl)
	ld	(bc), a
;src\hud.c:99: map_attr[i] = pal;
	pop	de
	push	de
	ld	hl, #_map_attr
	ld	a,	(hl+)
	ld	h, (hl)
	ld	l, a
	add	hl, de
	ld	c, l
	ld	b, h
	ldhl	sp,	#6
	ld	a, (hl)
	ld	(bc), a
;src\hud.c:100: row_pending |= (uint32_t)1 << y;
	ldhl	sp,	#2
	ld	b, (hl)
	ld	a, #0x01
	ld	c, #0x00
	ld	de, #0x0000
	inc	b
	jr	00135$
00134$:
	add	a, a
	rl	c
	rl	e
	rl	d
00135$:
	dec	b
	jr	NZ,00134$
	ld	hl, #_row_pending
	or	a, (hl)
	ld	(hl+), a
	ld	a, c
	or	a, (hl)
	ld	(hl+), a
	ld	a, e
	or	a, (hl)
	ld	(hl+), a
	ld	a, d
	or	a, (hl)
	ld	(hl), a
;src\hud.c:101: hud_dirty = 1;
	ld	hl, #_hud_dirty
	ld	(hl), #0x01
00107$:
;src\hud.c:102: }
	add	sp, #3
	pop	hl
	pop	af
	jp	(hl)
;src\hud.c:104: void put_row(uint8_t x, uint8_t y, uint8_t w, const uint8_t *tiles, const uint8_t *attrs) {
;	---------------------------------
; Function put_row
; ---------------------------------
_put_row::
	add	sp, #-3
	ldhl	sp,	#2
	ld	(hl-), a
	ld	(hl), e
;src\hud.c:107: if (y >= SCREEN_ROWS || x >= SCREEN_COLS) {
	ld	a, (hl)
	sub	a, #0x12
	jr	NC, 00109$
	inc	hl
	ld	a, (hl)
	sub	a, #0x14
;src\hud.c:108: return;
;src\hud.c:110: for (i = 0; i < w && (uint8_t)(x + i) < SCREEN_COLS; i++) {
	jr	NC, 00109$
	ld	c, #0x00
00107$:
	ld	a, c
	ldhl	sp,	#5
	sub	a, (hl)
	jr	NC, 00109$
	ldhl	sp,	#2
	ld	a, (hl-)
	dec	hl
	add	a, c
	ld	(hl), a
	sub	a, #0x14
	jr	NC, 00109$
;src\hud.c:111: put_tile((uint8_t)(x + i), y, tiles[i], attrs[i]);
	ldhl	sp,#8
	ld	a, (hl+)
	ld	e, a
	ld	d, (hl)
	ld	l, c
	ld	h, #0x00
	add	hl, de
	ld	e, l
	ld	d, h
	ld	a, (de)
	ld	b, a
	ldhl	sp,#6
	ld	a, (hl+)
	ld	e, a
	ld	d, (hl)
	ld	l, c
	ld	h, #0x00
	add	hl, de
	ld	e, l
	ld	d, h
	ld	a, (de)
	push	bc
	push	bc
	inc	sp
	push	af
	inc	sp
	ldhl	sp,	#5
	ld	a, (hl-)
	ld	e, a
	ld	a, (hl)
	call	_put_tile
	pop	bc
;src\hud.c:110: for (i = 0; i < w && (uint8_t)(x + i) < SCREEN_COLS; i++) {
	inc	c
	jr	00107$
00109$:
;src\hud.c:113: }
	add	sp, #3
	pop	hl
	add	sp, #5
	jp	(hl)
;src\hud.c:116: void screen_forget(void) {
;	---------------------------------
; Function screen_forget
; ---------------------------------
_screen_forget::
;src\hud.c:117: memset(map_tile, 0, MAP_BYTES);
	ld	a, (_map_tile)
	ld	hl, #_map_tile + 1
	ld	b, (hl)
	ld	de, #0x0240
	push	de
	ld	de, #0x0000
	push	de
	ld	c, a
	push	bc
	call	_memset
	add	sp, #6
;src\hud.c:118: memset(map_attr, 0, MAP_BYTES);
	ld	a, (_map_attr)
	ld	hl, #_map_attr + 1
	ld	b, (hl)
	ld	de, #0x0240
	push	de
	ld	de, #0x0000
	push	de
	ld	c, a
	push	bc
	call	_memset
	add	sp, #6
;src\hud.c:119: row_pending = 0x3FFFFul;
	ld	hl, #_row_pending
	ld	a,#0xff
	ld	(hl+),a
	ld	(hl+), a
	ld	a, #0x03
	ld	(hl+), a
	xor	a, a
	ld	(hl), a
;src\hud.c:120: hud_dirty = 1;
	ld	hl, #_hud_dirty
	ld	(hl), #0x01
;src\hud.c:121: }
	ret
;src\hud.c:123: void screen_fill(uint8_t tile, uint8_t pal) {
;	---------------------------------
; Function screen_fill
; ---------------------------------
_screen_fill::
	dec	sp
	dec	sp
	ldhl	sp,	#1
	ld	(hl-), a
	ld	(hl), e
;src\hud.c:126: for (y = 0; y < SCREEN_ROWS; y++) {
	ld	e, #0x00
;src\hud.c:127: for (x = 0; x < SCREEN_COLS; x++) {
00109$:
	ld	d, #0x00
00103$:
;src\hud.c:128: put_tile(x, y, tile, pal);
	push	de
	ldhl	sp,	#2
	ld	a, (hl+)
	ld	b, a
	ld	c, (hl)
	push	bc
	ld	a, d
	call	_put_tile
	pop	de
;src\hud.c:127: for (x = 0; x < SCREEN_COLS; x++) {
	inc	d
	ld	a, d
	sub	a, #0x14
	jr	C, 00103$
;src\hud.c:126: for (y = 0; y < SCREEN_ROWS; y++) {
	inc	e
	ld	a, e
	sub	a, #0x12
	jr	C, 00109$
;src\hud.c:131: }
	inc	sp
	inc	sp
	ret
;src\hud.c:133: static uint8_t glyph_tile(char c) {
;	---------------------------------
; Function glyph_tile
; ---------------------------------
_glyph_tile:
;src\hud.c:134: if (c >= '0' && c <= '9') {
	ld	c, a
	xor	a, #0x80
	sub	a, #0xb0
	jr	C, 00102$
	ld	e, c
	ld	a,#0x39
	ld	d,a
	sub	a, c
	bit	7, e
	jr	Z, 00137$
	bit	7, d
	jr	NZ, 00138$
	cp	a, a
	jr	00138$
00137$:
	bit	7, d
	jr	Z, 00138$
	scf
00138$:
	jr	C, 00102$
;src\hud.c:135: return (uint8_t)(T_DIGIT_0 + (uint8_t)(c - '0'));
	ld	a, c
	add	a, #0xd0
	add	a, #0x06
	ret
00102$:
;src\hud.c:137: if (c >= 'A' && c <= 'Z') {
	ld	a, c
	xor	a, #0x80
	sub	a, #0xc1
	jr	C, 00105$
	ld	e, c
	ld	a,#0x5a
	ld	d,a
	sub	a, c
	bit	7, e
	jr	Z, 00139$
	bit	7, d
	jr	NZ, 00140$
	cp	a, a
	jr	00140$
00139$:
	bit	7, d
	jr	Z, 00140$
	scf
00140$:
	jr	C, 00105$
;src\hud.c:138: return (uint8_t)(T_A + (uint8_t)(c - 'A'));
	ld	a, c
	add	a, #0xbf
	add	a, #0x10
	ret
00105$:
;src\hud.c:140: return T_CELL;
	xor	a, a
;src\hud.c:141: }
	ret
;src\hud.c:143: void text_at(uint8_t x, uint8_t y, const char *s, uint8_t pal) {
;	---------------------------------
; Function text_at
; ---------------------------------
_text_at::
	ld	d, a
;src\hud.c:144: while (*s && x < SCREEN_COLS) {
	ldhl	sp,	#2
	ld	a, (hl+)
	ld	c, a
	ld	b, (hl)
00102$:
	ld	a, (bc)
	ld	l, a
	or	a, a
	jr	Z, 00105$
	ld	a, d
	sub	a, #0x14
	jr	NC, 00105$
;src\hud.c:145: put_tile(x, y, glyph_tile(*s), pal);
	push	bc
	push	de
	ld	a, l
	call	_glyph_tile
	pop	de
	push	de
	ldhl	sp,	#8
	ld	h, (hl)
	push	hl
	inc	sp
	push	af
	inc	sp
	ld	a, d
	call	_put_tile
	pop	de
	pop	bc
;src\hud.c:146: x++;
	inc	d
;src\hud.c:147: s++;
	inc	bc
	jr	00102$
00105$:
;src\hud.c:149: }
	pop	hl
	add	sp, #3
	jp	(hl)
;src\hud.c:158: void number_at(uint8_t x, uint8_t y, uint16_t value, uint8_t digits, uint8_t pal) {
;	---------------------------------
; Function number_at
; ---------------------------------
_number_at::
	add	sp, #-7
	ldhl	sp,	#5
	ld	(hl-), a
	ld	(hl), e
;src\hud.c:162: if (digits > 5) {
	ld	a, #0x05
	ldhl	sp,	#11
	sub	a, (hl)
	jr	NC, 00102$
;src\hud.c:163: digits = 5;
	ld	(hl), #0x05
00102$:
;src\hud.c:165: for (i = digits; i > 0; i--) {
	ldhl	sp,	#11
	ld	a, (hl)
	ldhl	sp,	#6
	ld	(hl), a
00108$:
	ldhl	sp,	#6
	ld	a, (hl)
	or	a, a
	jr	Z, 00110$
;src\hud.c:166: uint16_t p = pow10[i - 1];
	ld	a, (hl)
	ldhl	sp,	#3
	ld	(hl), a
	dec	(hl)
	ld	a, (hl-)
	ld	(hl+), a
	rlca
	sbc	a, a
	ld	(hl-), a
	ld	a, (hl-)
	dec	hl
	ld	(hl), a
	ldhl	sp,	#3
	ld	a, (hl-)
	dec	hl
	ld	(hl-), a
	sla	(hl)
	inc	hl
	rl	(hl)
	pop	de
	push	de
	ld	hl, #_pow10
	add	hl, de
	push	hl
	ld	a, l
	ldhl	sp,	#4
	ld	(hl), a
	pop	hl
	ld	a, h
	ldhl	sp,	#3
	ld	(hl-), a
	ld	a, (hl+)
	ld	e, a
	ld	a, (hl-)
	ld	d, a
	ld	a, (de)
	ld	(hl+), a
	inc	de
	ld	a, (de)
	ld	(hl), a
;src\hud.c:169: while (value >= p) {
	ld	c, #0x00
00103$:
	ldhl	sp,	#9
	ld	e, l
	ld	d, h
	ldhl	sp,	#2
	ld	a, (de)
	inc	de
	sub	a, (hl)
	inc	hl
	ld	a, (de)
	sbc	a, (hl)
	jr	C, 00105$
;src\hud.c:170: value = (uint16_t)(value - p);
	ldhl	sp,#9
	ld	a, (hl+)
	ld	e, a
	ld	d, (hl)
	ldhl	sp,	#2
	ld	a,	(hl+)
	ld	h, (hl)
	ld	l, a
	ld	a, e
	sub	a, l
	ld	e, a
	ld	a, d
	sbc	a, h
	ldhl	sp,	#10
	ld	(hl-), a
	ld	(hl), e
;src\hud.c:171: d++;
	inc	c
	jr	00103$
00105$:
;src\hud.c:173: put_tile((uint8_t)(x + i - 1), y, (uint8_t)(T_DIGIT_0 + d), pal);
	ld	a, c
	add	a, #0x06
	ld	b, a
	ldhl	sp,	#5
	ld	a, (hl+)
	add	a, (hl)
	dec	a
	ldhl	sp,	#12
	ld	h, (hl)
	ld	l, b
	push	hl
	ldhl	sp,	#6
	ld	e, (hl)
	call	_put_tile
;src\hud.c:165: for (i = digits; i > 0; i--) {
	ldhl	sp,	#6
	dec	(hl)
	jr	00108$
00110$:
;src\hud.c:175: }
	add	sp, #7
	pop	hl
	add	sp, #4
	jp	(hl)
_pow10:
	.dw #0x0001
	.dw #0x000a
	.dw #0x0064
	.dw #0x03e8
	.dw #0x2710
;src\hud.c:178: void field_band(uint8_t y0, uint8_t h) {
;	---------------------------------
; Function field_band
; ---------------------------------
_field_band::
	dec	sp
;src\hud.c:181: for (y = y0; y < (uint8_t)(y0 + h) && y < SCREEN_ROWS; y++) {
	ld	c, a
	add	a,e
	ldhl	sp,	#0
	ld	(hl), a
	ld	e, c
00107$:
	ld	a, e
	ldhl	sp,	#0
	sub	a, (hl)
	jr	NC, 00109$
	ld	a, e
	sub	a, #0x12
	jr	NC, 00109$
;src\hud.c:182: for (x = 0; x < FIELD_W; x++) {
	ld	d, #0x00
00103$:
;src\hud.c:183: put_tile(x, y, T_PANEL, 0);
	push	de
	ld	hl, #0x05
	push	hl
	ld	a, d
	call	_put_tile
	pop	de
;src\hud.c:182: for (x = 0; x < FIELD_W; x++) {
	inc	d
	ld	a, d
	sub	a, #0x0a
	jr	C, 00103$
;src\hud.c:181: for (y = y0; y < (uint8_t)(y0 + h) && y < SCREEN_ROWS; y++) {
	inc	e
	jr	00107$
00109$:
;src\hud.c:186: }
	inc	sp
	ret
;src\hud.c:188: void hud_layout(void) {
;	---------------------------------
; Function hud_layout
; ---------------------------------
_hud_layout::
	dec	sp
	dec	sp
;src\hud.c:191: for (y = 0; y < SCREEN_ROWS; y++) {
	ldhl	sp,	#0
	ld	(hl), #0x00
00105$:
;src\hud.c:192: put_tile(PANEL_X, y, T_SEP, 0);
	ld	hl, #0x04
	push	hl
	ldhl	sp,	#2
	ld	e, (hl)
	ld	a, #0x0a
	call	_put_tile
;src\hud.c:193: for (x = (uint8_t)(PANEL_X + 1); x < SCREEN_COLS; x++) {
	ldhl	sp,	#1
	ld	(hl), #0x0b
00103$:
;src\hud.c:194: put_tile(x, y, T_PANEL, 0);
	ld	hl, #0x05
	push	hl
	ldhl	sp,	#2
	ld	a, (hl+)
	ld	e, a
	ld	a, (hl)
	call	_put_tile
;src\hud.c:193: for (x = (uint8_t)(PANEL_X + 1); x < SCREEN_COLS; x++) {
	ldhl	sp,	#1
	inc	(hl)
	ld	a, (hl)
	sub	a, #0x14
	jr	C, 00103$
;src\hud.c:191: for (y = 0; y < SCREEN_ROWS; y++) {
	dec	hl
	inc	(hl)
	ld	a, (hl)
	sub	a, #0x12
	jr	C, 00105$
;src\hud.c:197: text_at(11, 0, "SCORE", 0);
	ld	bc, #___str_0+0
	xor	a, a
	push	af
	inc	sp
	push	bc
	ld	e, #0x00
	ld	a, #0x0b
	call	_text_at
;src\hud.c:198: text_at(11, 3, "LEVEL", 0);
	ld	bc, #___str_1+0
	xor	a, a
	push	af
	inc	sp
	push	bc
	ld	e, #0x03
	ld	a, #0x0b
	call	_text_at
;src\hud.c:199: text_at(11, 6, "LINES", 0);
	ld	bc, #___str_2+0
	xor	a, a
	push	af
	inc	sp
	push	bc
	ld	e, #0x06
	ld	a, #0x0b
	call	_text_at
;src\hud.c:200: text_at(11, 9, "NEXT", 0);
	ld	bc, #___str_3+0
	xor	a, a
	push	af
	inc	sp
	push	bc
	ld	e, #0x09
	ld	a, #0x0b
	call	_text_at
;src\hud.c:201: text_at(11, 15, "HI", 0);
	xor	a, a
	push	af
	inc	sp
	ld	de, #___str_4
	push	de
	ld	e, #0x0f
	ld	a, #0x0b
;src\hud.c:202: hud_paint();
	call	_text_at
	pop	hl
	jp	_hud_paint
;src\hud.c:203: }
	inc	sp
	inc	sp
	ret
___str_0:
	.ascii "SCORE"
	.db 0x00
___str_1:
	.ascii "LEVEL"
	.db 0x00
___str_2:
	.ascii "LINES"
	.db 0x00
___str_3:
	.ascii "NEXT"
	.db 0x00
___str_4:
	.ascii "HI"
	.db 0x00
;src\hud.c:205: void hud_paint(void) {
;	---------------------------------
; Function hud_paint
; ---------------------------------
_hud_paint::
;src\hud.c:208: number_at(11, 1, score, 5, 0);
	ld	hl, #0x05
	push	hl
	ld	a, (_score)
	ld	e, a
	ld	hl, #_score + 1
	ld	d, (hl)
	push	de
	ld	e, #0x01
	ld	a, #0x0b
	call	_number_at
;src\hud.c:209: number_at(11, 4, level, 2, 0);
	ld	a, (_level)
	ld	c, a
	ld	b, #0x00
	ld	hl, #0x02
	push	hl
	push	bc
	ld	e, #0x04
	ld	a, #0x0b
	call	_number_at
;src\hud.c:210: number_at(11, 7, (uint16_t)((lines_total > 999u) ? 999u : lines_total), 3, 0);
	ld	a, (_lines_total)
	ld	c, a
	ld	hl, #_lines_total + 1
	ld	b, (hl)
	ld	a, #0xe7
	cp	a, c
	ld	a, #0x03
	sbc	a, b
	jr	NC, 00109$
	ld	bc, #0x03e7
	jr	00110$
00109$:
	ld	a, (_lines_total)
	ld	c, a
	ld	hl, #_lines_total + 1
	ld	b, (hl)
00110$:
	ld	hl, #0x03
	push	hl
	push	bc
	ld	e, #0x07
	ld	a, #0x0b
	call	_number_at
;src\hud.c:211: number_at(11, 16, best, 5, 0);
	ld	hl, #0x05
	push	hl
	ld	a, (_best)
	ld	e, a
	ld	hl, #_best + 1
	ld	d, (hl)
	push	de
	ld	e, #0x10
	ld	a, #0x0b
	call	_number_at
;src\hud.c:213: for (y = 10; y < 14; y++) {
	ld	e, #0x0a
;src\hud.c:214: for (x = 12; x < 17; x++) {
00112$:
	ld	d, #0x0c
00103$:
;src\hud.c:215: put_tile(x, y, T_PANEL, 0);
	push	de
	ld	hl, #0x05
	push	hl
	ld	a, d
	call	_put_tile
	pop	de
;src\hud.c:214: for (x = 12; x < 17; x++) {
	inc	d
	ld	a, d
	sub	a, #0x11
	jr	C, 00103$
;src\hud.c:213: for (y = 10; y < 14; y++) {
	inc	e
	ld	a, e
	sub	a, #0x0e
	jr	C, 00112$
;src\hud.c:218: field_mini(field_next(), 13, 10);
	call	_field_next
	ld	h, #0x0a
	push	hl
	inc	sp
	ld	e, #0x0d
	call	_field_mini
;src\hud.c:219: }
	ret
	.area _CODE
	.area _INITIALIZER
__xinit__hud_dirty:
	.db #0x01	; 1
__xinit__row_pending:
	.byte #0xff, #0xff, #0x03, #0x00	; 262143
	.area _CABS (ABS)
