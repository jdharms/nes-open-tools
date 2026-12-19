"""Integration tests: Peach's eye color against the real vanilla ROM."""

from pathlib import Path

import pytest

from golf.core.cutscene_sprites import parse_metasprite
from golf.core.graphics_codec import load_graphics_table
from golf.core.patches import PatchStack, peach_eyes_patch
from golf.core.patches.peach_eyes import (
    EYES_PTR_HI,
    EYES_PTR_LO,
    OPEN_EYES_ADDR,
    PEACH_BANK,
    VANILLA_OPEN_EYES,
    VANILLA_OPEN_EYES_ADDR,
)
from golf.core.rom_reader import RomReader
from golf.physics.nes import NesMachine
from golf.randomizer.build import unfinished_steps
from golf.randomizer.catalog import US_ROM, Catalog, HoleStore
from golf.randomizer.curation import CurationSnapshot
from golf.randomizer.generate import generate
from golf.randomizer.manifest import Settings
from tests.prg_writer import PrgImageWriter

ROOT = Path(__file__).resolve().parents[2]
ROM_PATH = ROOT / "nes_open_us.nes"

pytestmark = pytest.mark.skipif(
    not ROM_PATH.exists(), reason=f"{ROM_PATH.name} not present"
)

GREEN_DETAIL_PALETTE_ADDR = 0x95FE
LOAD_GREEN_DETAIL_VIEW_TILESET = 0x95C6
DRAW_GREEN_DETAIL_VIEW = 0x95A9
#: the putting setup a ball at rest on a green in view goes to: the palettes, then
#: RunSwingSpeedPanel's frame loop, with no redraw of the view between
START_PUTTING = 0x88A8
FLAG_TILES = {0xFA, 0xFB, 0xFC}
CUP_TILE = 0x2D
MAYBE_IS_PUTTING_FLAG = 0xD4
PALETTE_BUFFER = 0x0476
#: the flag drawn on the green view while not putting (LD_8F36)
FLAG_METASPRITE = 0x8F62
#: LoadGreenDetailViewTileset: the overlay, then one of the backdrop tables (each
#: loads Peach's stream, bank 4 $96C7), then the nametable
OVERLAY = (0x0E, 0xA640)
BACKDROPS = (0x9699, 0x96A6, 0x96B3)
NAMETABLE = (0, 0xB70D)
#: the two hair pixels: plane 0 and plane 1 bytes of their rows
HAIR_PIXEL_BYTES = [0x00B0, 0x00B8, 0x00C1, 0x00C9]
BALL_TILES = (0x2E, 0xEE)


@pytest.fixture(scope="module")
def vanilla() -> bytes:
    return ROM_PATH.read_bytes()


@pytest.fixture(scope="module")
def patched(vanilla) -> bytes:
    return PatchStack([peach_eyes_patch()]).build(vanilla).rom


def green_view_vram(rom: RomReader, backdrop: int):
    vram = None
    for bank, addr in (OVERLAY, (4, backdrop), NAMETABLE):
        _, vram = load_graphics_table(rom, bank, addr, vram)
    assert vram is not None
    return vram


def sprite_palettes(rom_bytes: bytes, putting: bool) -> list[bytes]:
    """The four sprite palettes LoadGreenDetailViewTileset leaves in PaletteBuffer."""
    machine = NesMachine(RomReader.from_bytes(rom_bytes), ppu=True)
    machine.memory[MAYBE_IS_PUTTING_FLAG] = int(putting)
    machine.call(LOAD_GREEN_DETAIL_VIEW_TILESET, bank=PEACH_BANK)
    sprites = bytes(machine.memory[PALETTE_BUFFER + 16 : PALETTE_BUFFER + 32])
    return [sprites[i : i + 4] for i in range(0, 16, 4)]


def test_the_ball_uses_only_palette_2s_white(vanilla):
    rom = RomReader.from_bytes(vanilla)
    palette = rom.read_switched(GREEN_DETAIL_PALETTE_ADDR, PEACH_BANK, 32)
    assert palette[24:28] == bytes([0x0F, 0x30, 0x16, 0x16])
    vram = green_view_vram(rom, BACKDROPS[0])
    for tile in BALL_TILES:
        assert {c for row in vram.tile(tile) for c in row} == {0, 1}


def test_vanilla_open_eyes_frame(vanilla):
    rom = RomReader.from_bytes(vanilla)
    data = rom.read_switched(VANILLA_OPEN_EYES_ADDR, PEACH_BANK, 11)
    assert data == VANILLA_OPEN_EYES


@pytest.mark.parametrize("backdrop", BACKDROPS, ids=lambda a: f"${a:04X}")
def test_only_the_two_hair_pixels_change(vanilla, patched, backdrop):
    before = green_view_vram(RomReader.from_bytes(vanilla), backdrop)
    after = green_view_vram(RomReader.from_bytes(patched), backdrop)
    changed = [a for a in range(len(before.data)) if before.data[a] != after.data[a]]
    assert changed == HAIR_PIXEL_BYTES
    assert before.tile(0x0B)[0][0] == before.tile(0x0C)[1][7] == 3
    assert after.tile(0x0B)[0][0] == after.tile(0x0C)[1][7] == 0


def test_the_flag_uses_palette_2s_white_and_red(vanilla):
    rom = RomReader.from_bytes(vanilla)
    flag = parse_metasprite(rom.read_switched(FLAG_METASPRITE, PEACH_BANK, 32))
    vram = green_view_vram(rom, BACKDROPS[0])
    colors = {
        c
        for s in flag.sprites
        if s.attr & 3 == 2
        for row in vram.tile(s.tile)
        for c in row
    }
    assert colors == {0, 1, 2}  # white and red: color 3 is free


def test_the_flag_view_keeps_the_vanilla_palettes(vanilla, patched):
    assert sprite_palettes(patched, putting=False) == sprite_palettes(
        vanilla, putting=False
    )


def test_putting_gives_palette_2_skin_and_the_iris(vanilla, patched):
    before = sprite_palettes(vanilla, putting=True)
    after = sprite_palettes(patched, putting=True)
    assert before[2] == bytes([0x0F, 0x30, 0x16, 0x16])
    assert after[2] == bytes([0x0F, 0x30, 0x36, 0x21])
    # white and skin match palette 1, which the rest of her face uses
    assert after[2][1:3] == after[1][1:3]
    assert after[:2] + after[3:] == before[:2] + before[3:]


def putting_frames(rom_bytes: bytes, count: int = 30) -> list[tuple[set[int], bytes]]:
    """Each frame shown from the flag view into putting, as the PPU holds it: the
    tiles of the sprites on screen, and sprite palette 2."""
    machine = NesMachine(RomReader.from_bytes(rom_bytes), ppu=True)
    ppu = machine.ppu
    assert ppu is not None
    machine.memory[0x11] = 0x1E  # the PpuMask shadow: show sprites and background
    machine.memory[0x10] = 0x90  # PpuCtrl_Cache: NMI on
    # the flag and the ball apart, mid-green
    machine.memory[0xA5] = machine.memory[0xA6] = 0x60
    machine.call(DRAW_GREEN_DETAIL_VIEW, bank=PEACH_BANK)

    frames: list[tuple[set[int], bytes]] = []

    def on_frame(_: int) -> None:
        # the NMI has not run yet, so this is the frame that just ended
        tiles = {ppu.oam[i + 1] for i in range(0, 256, 4) if ppu.oam[i] < 0xF0}
        frames.append((tiles, bytes(ppu.vram[0x3F19:0x3F1C])))

    machine.call(0xD892)  # show the flag view's palettes, unfaded
    machine.call(0xCD74)  # WaitForVblank
    machine.on_frame = on_frame
    machine.memory[MAYBE_IS_PUTTING_FLAG] = 1
    machine.call(START_PUTTING, bank=PEACH_BANK, stop=lambda: len(frames) >= count)
    return frames


def test_the_flag_is_gone_before_its_red_is(vanilla, patched):
    before, after = putting_frames(vanilla), putting_frames(patched)
    # the case is real: the flag is up as putting starts, and vanilla still shows it on
    # the frame the putting palettes arrive, which the patch may not
    assert before[0][0] >= FLAG_TILES
    assert after[0] == before[0]
    red = bytes([0x30, 0x16, 0x16])
    arrival = next(i for i, (_, palette) in enumerate(after) if palette != red)
    assert before[arrival][0] & FLAG_TILES
    for tiles, palette in after:
        assert palette == red or not tiles & FLAG_TILES
    # nothing else blinks: the other sprites match vanilla's on every frame
    assert [t - FLAG_TILES for t, _ in after] == [t - FLAG_TILES for t, _ in before]
    assert all(CUP_TILE in tiles for tiles, _ in after)
    assert after[-1][1] == bytes([0x30, 0x36, 0x21])


def test_the_open_eyes_draw_the_irises_on_palette_2(patched):
    rom = RomReader.from_bytes(patched)
    lo = rom.read_switched(EYES_PTR_LO, PEACH_BANK)[0]
    hi = rom.read_switched(EYES_PTR_HI, PEACH_BANK)[0]
    assert hi << 8 | lo == OPEN_EYES_ADDR
    frame = parse_metasprite(rom.read_switched(OPEN_EYES_ADDR, PEACH_BANK, 32))
    assert {s.tile: s.attr & 3 for s in frame.sprites} == {0x0A: 1, 0x0B: 2, 0x0C: 2}


def test_it_fits_a_randomizer_seed_with_mercy_tap_in(vanilla, vanilla_courses):
    catalog = Catalog.load()
    manifest = generate(
        catalog,
        CurationSnapshot.load(),
        Settings(
            prng_seed="peach-eyes",
            sources=frozenset({US_ROM}),
            music="nes_us",
            mercy_point=10,
        ),
    )
    steps = unfinished_steps(manifest, catalog, HoleStore(vanilla_courses), vanilla)
    names = {s.name for s in steps}
    assert {"swing_speed_hud", "peach_dress", "mercy_tap_in", "peach_eyes"} <= names
    build = PatchStack(steps).build(vanilla)
    assert peach_eyes_patch().is_applied(PrgImageWriter(build.rom[16:]))
