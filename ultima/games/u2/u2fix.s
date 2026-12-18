;;; u2fix.s -- fixes to the game's own bugs, always in.  In the driver's segment.
;;;
;;; The first two are in ULTIMA's $69C9, the search for a person or monster on the
;;; square next to the party, in the direction $19/$1A (each $FF, 0 or 1).
;;; Its callers are Attack ($6FAB), Fire ($781D), Offer ($7E49) and Transact
;;; ($81E2); it returns the entry of the MON table at $8F00 in X, and 0 for
;;; nobody.  The bugs were found by Aleksi Eeben in his VIC 20 port of
;;; Ultima II and fixed in its C64 sibling, "Ultima II Grand"; the code here
;;; is the collection's own.
;;;
;;; Entry 0.  The loop ($69D7-$69EF) counts X from 31 down to 1, so entry 0,
;;; which every town's MON file fills with a person (mostly the guard, tile
;;; $60), can be neither attacked nor talked to nor paid.  build.py's
;;; PATCHES let the loop run down to 0 ($69EE BNE -> BPL) and test the four
;;; callers' CPX #$00 against $FF instead, which the loop leaves in X when it
;;; finds nobody.  (Entry 0 still stands still, as before: the monsters'
;;; turn at $52F5 skips it too.)
;;;
;;; The edge.  $69C9 adds the direction to the party's square without
;;; wrapping, so on the surface's edge (the bridge between the continents in
;;; 300 B.C. and 1990 A.D.) the square is 64 or $FF, and no one is ever
;;; there -- while a monster's move ($5389) wraps, and its attack reaches
;;; the party.  build.py points $69C9 here: the square, each coordinate
;;; AND #$3F, and on into the search.

fx_near:
        clc
        lda $02
        adc $19
        and #$3f
        sta $23
        clc
        lda $03
        adc $1a
        and #$3f
        sta $24
        jmp $69d7

;;; The text window's split.  SUBS' raster IRQ switches at two lines from its
;;; table at $47C6-$47CF: at $47C6 ($30) to the top half's look, at $47C7
;;; ($D6) to the text rows': $D011, $D018 (the ROM font), $D016, $D021 (dark
;;; grey).  The text rows start at line $D7, a badline, and the second
;;; handler ($477A, through the KERNAL's IRQ entry) stores $D011 and $D018
;;; at line $D7's first cycles, $D016 and $D021 only after the VIC has held
;;; the CPU for the rest of that line: the text rows' first pixel line keeps
;;; the map's background.  (Found by Aleksi Eeben, "Ultima II Grand", which
;;; stores them at a fixed time.)  In a dungeon or in space the top half is a
;;; multicolour bitmap ($4096 -> $4852) and all four change.
;;;
;;; build.py moves the IRQ to $D4 ($47C7) and points $477A here: wait for
;;; line $D6, then store $D018, $D011 and $D021 4 cycles apart from line
;;; $D6's cycle 57-63 on (PAL 63 cycles a line, NTSC 65): after line $D6's
;;; last character fetch (cycle 54), before line $D7's first (15) and the
;;; badline's hold on the CPU (from 12), whichever of the 7 cycles the wait
;;; loop leaves.  On the map only $D018 and $D021 change.  $D016 follows; it
;;; changes only from the bitmap's multicolour, which in text rows touches
;;; characters coloured 8 and up, and the game's text is white ($0286 = 1).
;;; An IRQ that comes late (interrupts were masked) stores at once, as the
;;; original did.  A sprite on these lines would steal cycles and make the
;;; stores late.

SP_LINE = $d6                   ; the line before the text rows'

sp_text:
        sei                     ; (as $477A)
        lda $4d
        bne sp_done             ; the screen blanked: nothing, as $477D
        lda $d012
        cmp #SP_LINE
        bcs sp_now              ; late: at once
        cmp #SP_LINE - 2
        bcc sp_now              ; a frame late, or past line 255
        lda #SP_LINE
-       cmp $d012               ; the line comes at one of 7 cycles
        bne -
        ldy #7                  ; 39 cycles
-       dey
        bne -
        bit $00
        ldx $47cb               ; $D018: the text rows' font
        ldy $47cf               ; $D021: their background
        lda $47c9               ; $D011: text mode
        stx $d018               ; s + 54 cycles into the line, s = 3-9
        sta $d011
        sty $d021
        jmp sp_016
sp_now: lda $47cb
        sta $d018
        lda $47c9
        sta $d011
        lda $47cf
        sta $d021
sp_016: lda $47cd
        sta $d016
sp_done:
        jmp $4799               ; the next split's line, the vector, the tail

;;; A pirate ship boarded is gone.  A pirate is monster tile $48, the
;;; frigate's own map byte (spawned on water, $5585), and Board ($72FB, with
;;; item $8EAC) takes the frigate on the party's square: it turns the square
;;; to water and the party's transport to a frigate, but leaves the pirate's
;;; entry in the MON table, which draws its frigate again as soon as it
;;; moves -- another ship to board.  build.py points Board's $7347 (LDA #$00 /
;;; TAY, before STA ($08),Y, the square) here: an entry of tile $48 on the
;;; party's square is cleared first.  ($08) is the square's, kept.

fx_board:
        ldx #$1f
-       lda $8f60,x
        cmp #$48
        bne +
        lda $8f00,x
        cmp $02
        bne +
        lda $8f20,x
        cmp $03
        bne +
        lda #$00                ; the pirate: no one
        sta $8f60,x
        sta $8f40,x
+       dex
        bpl -
        lda #$00                ; (as $7347)
        tay
        rts

;;; Launching from a town saves on the surface at the town's square.  Launch
;;; on Earth in a town ($7B07) loads the surface map but keeps $02/$03, the
;;; party's square in the town, parks the rocket there ($8E33-$8E35) and
;;; saves ($68A9) before space: a game started from that save -- after a death
;;; in space, which stops the game, or switching off -- has the party on a
;;; rocket at the town's coordinates on the surface, often water.  build.py
;;; points $7B0C (the town's branch) here: the surface as before, the party
;;; on the town's square ($8E24/$8E25, set by Enter), no rocket parked (the
;;; shuttle stayed in the town, which keeps its shuttles), then the save.

fx_launch:
        lda #$00                ; (as $7B0C-$7B13)
        sta $8e14
        jsr $67a1
        lda $8e24               ; the town's square on the surface
        sta $02
        lda $8e25
        sta $03
        lda #$00
        sta $8e33               ; no rocket parked
        jmp $7b23               ; JSR $68A9: the save, then space

;;; In the dark, the squares around the party.  $14, $15 and $16 (the party's
;;; square, the one ahead, the one behind) are set only by DNGNDRAW after it
;;; draws ($9699-$96DA, ending in RTS); the dungeon turn ($590A) draws only
;;; with a torch burning, so in the dark Advance, Retreat, Klimb and Descend
;;; go by the squares last drawn (or, just in, by the surface's).  build.py
;;; points the dark branch's JSR $4096 ($590E, which clears the view) here:
;;; the view cleared, then the three squares.

fx_dark:
        jsr $4096
        jmp $9699
