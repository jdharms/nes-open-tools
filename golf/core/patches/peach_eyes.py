"""
Peach's eyes: give the Princess Peach sprite in the putting view's left panel an iris
color of her own.

In vanilla her irises are her hair color. `DrawPeachPanel` (bank 13 `$BE0B`) draws her
open eyes from `$BF52`: three sprites, tiles `$0A`-`$0C`, sharing sprite palette 1
(`0F 30 36 28`: white, skin, hair). A sprite has three colors, and the eyes need white and
skin, so the 1-2 pixel irises in `$0B` and `$0C` take the third, the hair's `$28`. The
blinking frames (`$BF5D`, `$BF68`) show no iris.

The palette
-----------

Every sprite palette on the green detail view is full but one slot. Palette 0 is her
dress, skin and hair; palette 1 her head; palette 3 the cup, aim cursor, meter and the
swing speed labels. Palette 2 (`0F 30 16 16`) is the ball's, white only, and the flag's
(`$8F62`, tiles `$FA`-`$FC`), white and the red in color 2; color 3 is unused.

But the flag and Peach are never drawn together. `LD_8F36` draws the flag only while
`MaybeIsPuttingFlag` (`$D4`) is clear and the cup while it is set, and `DrawPeachPanel`
draws Peach only while it is set. `LoadGreenDetailViewTileset` (`$95C6`) already loads a
different palette by that flag: with it clear it overwrites sprite palette 1 (Peach's)
with `0F 0F 2B 30` from `$961E`, so the game must reload the palettes whenever the flag
changes, or Peach would be drawn in those colors after the landing view.

So a hook on that branch, run only while putting, writes skin (`$36`) and the iris color
into palette 2's colors 2 and 3 in `PaletteBuffer` (`$0476` + `$1A`, `$1B`). The flag view
keeps the vanilla palette and its red.

When a shot comes to rest on a green already in view, the game does not redraw the view:
`$88A8` calls only the palette half of the loader (`$95EB`) and queues the upload, and the
sprites are next drawn a frame later. The flag is still in the OAM buffer for the frame
the new palette arrives on, and would flash skin-colored. So the hook first moves the
flag's three tiles off screen in the buffer. The NMI copies the sprites and then the
palette in one vblank, so the flag is gone by the frame its red is. The cup under it and
the ball are other tiles and stay.

The other writes
----------------

- **The open-eye metasprite**: one chunk with one attribute for all three sprites, 11
  bytes, packed between the pointer tables and the other eye frames. Giving `$0A` and
  the other two different palettes takes two chunks, 13 bytes, so the new frame goes in
  the dead `StoreBallHeadingAndPinDistance` past `swing_speed_hud`'s hook, at `$BAE5`
  (ADR 0030), with the palette hook after it.
- **Its pointer**: entry 3 of `PeachEyesMetaspritePtrLoTable`/`HiTable` (`$BF4D`/`$BF51`),
  the open eyes, from `$BF52` to `$BAE5`.
- **The splice**: `LDA $D4 / BNE` at `$95F0` becomes `JMP` to the hook; the branch's
  offset byte at `$95F3` is left unreached.
- **Two hair pixels**: `$0B` (column 0, row 0) and `$0C` (column 7, row 1) each hold one
  pixel of the hairline in color 3, which on palette 2 would turn the iris color. Both
  are cleared to transparent, which the panel's black backdrop shows through. Peach's
  tiles load from bank 4's stream `$96C7`, shared by all four green backdrops, and these
  four bytes are inside one literal run (`$973D`, PPU `$00AE`-`$00D7`), so the edit is
  in place: plane 0 and 1 of each pixel's row.

Sprites per scanline are unchanged: the open-eye frame is still three sprites.
`peach_dress` writes sprite palette 0, so the two combine.
"""

from golf.core import rom_utils
from golf.core.asm6502 import Program, assemble
from golf.core.palettes import distinct_nes_entries

from .byte_patch import BytePatch
from .composite import CompositePatch

PEACH_BANK = 13
TILE_BANK = 4

SKIN = 0x36
HAIR = 0x28
DEFAULT_EYE_COLOR = 0x21

#: PaletteBuffer + $1A: sprite palette 2, color 2 (color 3 follows)
PALETTE_2_COLOR_2 = 0x0476 + 0x1A

#: the flag's tiles ($8F62) are $FA-$FC; the cup in the same metasprite is $2D
FLAG_FIRST_TILE = 0xFA
FLAG_LAST_TILE = 0xFC
OAM_BUFFER = 0x0200

#: the vanilla open-eye frame: $83 (3 sprites, one attribute), palette 1, then
#: dY, tile, dX for tiles $0A-$0C
VANILLA_OPEN_EYES_ADDR = 0xBF52
VANILLA_OPEN_EYES = bytes.fromhex("83 01 10 0A 08 10 0B 10 10 0C 18")
#: $0A on palette 1, then $0B and $0C on palette 2
OPEN_EYES = bytes.fromhex("C1 01 10 0A 08 82 02 10 0B 10 10 0C 18")

#: past swing_speed_hud's 19 bytes in StoreBallHeadingAndPinDistance (ADR 0030):
#: the new open-eye frame, then the palette hook
OPEN_EYES_ADDR = 0xBAE5
HOOK_ADDR = OPEN_EYES_ADDR + len(OPEN_EYES)
#: the rest of StoreBallHeadingAndPinDistance ($BAE5-$BB6C)
FREE_LIMIT = 0xBB6D - OPEN_EYES_ADDR
#: its vanilla bytes, for the 55 the frame and hook replace
FREE_SITE_ORIGINAL = bytes.fromhex(
    "03 A5 DF 85 04 20 CD B9 85 26 20 A7 B9 38 E5 26"
    " 8D B6 05 20 A7 B9 49 80 8D B7 05 A5 A7 38 E5 AD"
    " 85 00 A5 A8 E5 AE 85 8C 10 0D A9 00 38 E5 00 85"
    " 00 A9 00 E5 8C 85 8C"
)

#: PeachEyesMetaspritePtrLoTable/HiTable, entry 3 (the open eyes)
EYES_PTR_LO = 0xBF4D
EYES_PTR_HI = 0xBF51

#: LoadGreenDetailViewTileset's LDA MaybeIsPuttingFlag / BNE (its operand at $95F3)
SPLICE_ADDR = 0x95F0
SPLICE_ORIGINAL = bytes([0xA5, 0xD4, 0xD0])
#: the not-putting path the splice skipped: JSR CopyInlineMemoryBlock ... / RTS
NOT_PUTTING_PATH = 0x95F4

#: (address, original, patched) in bank 4's literal run at $973D: one plane byte of
#: each hair pixel's row
HAIR_PIXEL_EDITS = (
    (0x9741, 0x80, 0x00),  # PPU $00B0: tile $0B row 0, plane 0, column 0
    (0x9749, 0xBF, 0x3F),  # PPU $00B8: tile $0B row 0, plane 1, column 0
    (0x9752, 0x19, 0x18),  # PPU $00C1: tile $0C row 1, plane 0, column 7
    (0x975A, 0xC1, 0xC0),  # PPU $00C9: tile $0C row 1, plane 1, column 7
)


def hook_program(color: int) -> Program:
    """The palette hook: while putting, the flag leaves the OAM buffer and palette 2
    gets skin and the iris color."""
    return assemble(
        """
        PeachEyesPalette:
            lda MaybeIsPuttingFlag
            bne Putting
            jmp NotPutting
        Putting:
            ldx #0
        HideFlag:
            lda OamBuffer + 1,x
            cmp #FLAG_FIRST_TILE
            bcc NextSprite
            cmp #FLAG_LAST_TILE + 1
            bcs NextSprite
            lda #$F0
            sta OamBuffer,x
        NextSprite:
            inx
            inx
            inx
            inx
            bne HideFlag
            lda #SKIN
            sta Palette2Color2
            lda #IRIS
            sta Palette2Color2 + 1
            rts
        """,
        HOOK_ADDR,
        {
            "MaybeIsPuttingFlag": 0xD4,
            "NotPutting": NOT_PUTTING_PATH,
            "Palette2Color2": PALETTE_2_COLOR_2,
            "OamBuffer": OAM_BUFFER,
            "FLAG_FIRST_TILE": FLAG_FIRST_TILE,
            "FLAG_LAST_TILE": FLAG_LAST_TILE,
            "SKIN": SKIN,
            "IRIS": color,
        },
    )


def _bank13(addr: int) -> int:
    return rom_utils.cpu_to_prg_switched(addr, PEACH_BANK)


def peach_eyes_patch(color: int = DEFAULT_EYE_COLOR) -> CompositePatch[BytePatch]:
    """Give Peach's irises NES color `color`, any but a spare black, her skin or hair."""
    if color not in distinct_nes_entries():
        raise ValueError(f"${color:02X} is not an NES color, or is a spare black")
    if color in (SKIN, HAIR):
        raise ValueError(f"${color:02X} is Peach's skin or hair; the iris would vanish")
    block = OPEN_EYES + hook_program(color).code
    if len(block) > FREE_LIMIT:
        raise ValueError(
            f"the frame and hook are {len(block)} bytes; "
            f"StoreBallHeadingAndPinDistance has {FREE_LIMIT} left"
        )
    if len(block) != len(FREE_SITE_ORIGINAL):
        raise ValueError(
            f"the frame and hook are {len(block)} bytes; "
            f"make FREE_SITE_ORIGINAL cover them"
        )
    patches = [
        BytePatch(
            name="peach_eyes_block",
            description=(
                f"The open-eye frame with tiles $0B-$0C on palette 2, and the palette "
                f"hook, at ${OPEN_EYES_ADDR:04X} in StoreBallHeadingAndPinDistance "
                f"(maybe dead)"
            ),
            prg_offset=_bank13(OPEN_EYES_ADDR),
            original=FREE_SITE_ORIGINAL,
            patched=block,
        ),
        BytePatch(
            name="peach_eyes_splice",
            description="Jump to the palette hook from LoadGreenDetailViewTileset",
            prg_offset=_bank13(SPLICE_ADDR),
            original=SPLICE_ORIGINAL,
            patched=bytes([0x4C, HOOK_ADDR & 0xFF, HOOK_ADDR >> 8]),
        ),
        BytePatch(
            name="peach_eyes_pointer_lo",
            description="Point the open-eye frame at the new metasprite (low byte)",
            prg_offset=_bank13(EYES_PTR_LO),
            original=bytes([VANILLA_OPEN_EYES_ADDR & 0xFF]),
            patched=bytes([OPEN_EYES_ADDR & 0xFF]),
        ),
        BytePatch(
            name="peach_eyes_pointer_hi",
            description="Point the open-eye frame at the new metasprite (high byte)",
            prg_offset=_bank13(EYES_PTR_HI),
            original=bytes([VANILLA_OPEN_EYES_ADDR >> 8]),
            patched=bytes([OPEN_EYES_ADDR >> 8]),
        ),
        *(
            BytePatch(
                name=f"peach_eyes_hair_pixel_{addr:04x}",
                description=f"Clear a hair pixel beside an iris (bank 4 ${addr:04X})",
                prg_offset=rom_utils.cpu_to_prg_switched(addr, TILE_BANK),
                original=bytes([original]),
                patched=bytes([patched]),
            )
            for addr, original, patched in HAIR_PIXEL_EDITS
        ),
    ]
    return CompositePatch(
        name="peach_eyes",
        description=f"Give Peach's irises color ${color:02X} in the putting view",
        patches=patches,
    )
