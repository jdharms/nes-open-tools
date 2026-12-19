"""Native batch physics against the Python model checked by the ROM oracles."""

import math
import random
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from golf.core.rom_reader import RomReader
from golf.difficulty import native_solver
from golf.difficulty.landing import LIE_CLASSES, _build_part
from golf.difficulty.player import Intent, Position, Skill, outcomes
from golf.difficulty.shot_scenes import ShotScenes
from golf.difficulty.solver import _make_context
from golf.formats.hole_data import HoleData
from golf.physics.perspective import PerspectiveScene
from golf.physics.scene import SceneTables, build_scene
from golf.physics.shot import Flag, simulate
from golf.physics.state import PUTTER, Ball, Lie, ShotInput, Spin
from golf.physics.tables import PhysicsTables
from golf.physics.terrain import HoleGround, TerrainTables

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def library(tmp_path_factory) -> str:
    if shutil.which("cargo") is None:
        pytest.skip("native solver requires Cargo")
    return str(native_solver.build(tmp_path_factory.mktemp("difficulty-native-rom")))


@pytest.fixture(scope="module")
def rom() -> RomReader:
    path = ROOT / "nes_open_us.nes"
    if not path.exists():
        pytest.skip("nes_open_us.nes is absent")
    return RomReader(str(path))


class ShotMaker:
    """
    Seeded shots on one hole that reach the rare branches of the physics.

    Shots from anywhere to anywhere seldom meet the cup, the flagstick, a water skip or
    a plugged lie, so each family below aims at one of them.
    """

    def __init__(self, ground: HoleGround, flag: Flag, seed: str):
        self.rng = random.Random(seed)
        self.pin = flag.x >> 8, flag.y >> 8
        self.spots: dict[int, list[tuple[int, int]]] = {}
        for y in range(ground.bottom_y):
            for x in range(176):
                lie = ground.classify(x, 0, y, 0).lie
                self.spots.setdefault(lie, []).append((x, y))
        self.dry = [
            lie for lie in self.spots if lie not in (Lie.WATER, Lie.OUT_OF_BOUNDS)
        ]

    def near(self, target: tuple[int, int], reach: float, lies=None):
        """A dry spot within `reach` pixels of `target`, and its lie."""
        found = [
            (spot, lie)
            for lie in (self.dry if lies is None else lies)
            for spot in self.spots.get(lie, ())
            if 0 < math.dist(spot, target) <= reach
        ]
        return self.rng.choice(found) if found else None

    def shot(self, start, lie: int, target, spread: int, **chosen) -> ShotInput:
        """A shot from `start` within `spread` aim steps of `target`."""
        rng = self.rng
        toward = math.atan2(target[0] - start[0], start[1] - target[1])
        values = {
            "club": rng.randrange(16),
            "swing_speed": rng.randrange(3),
            "power_stop": rng.randrange(0x39),
            "accuracy_stop": rng.randrange(0x60),
            "hi_lo": rng.randint(-1, 1),
            "spin": rng.choice(list(Spin)),
            "aim": round(toward * 128 / math.pi + rng.randint(-spread, spread)) % 256,
            "x": start[0],
            "y": start[1],
            "x_fraction": rng.randrange(256),
            "y_fraction": rng.randrange(256),
            "frames_to_impact": rng.randrange(60),
            "bunker_depth": rng.randrange(3) if lie == Lie.BUNKER else 0,
            "rng_state": rng.randrange(0x10000),
        }
        return ShotInput(**(values | chosen))

    def anywhere(self, count: int) -> list[ShotInput]:
        shots = []
        for _ in range(count):
            lie = self.rng.choice(self.dry)
            start = self.rng.choice(self.spots[lie])
            shots.append(self.shot(start, lie, self.pin, 128))
        return shots

    def putts(self, count: int) -> list[ShotInput]:
        """Putts of every length and strength: holed, lipped out and run past."""
        shots = []
        for _ in range(count):
            if found := self.near(self.pin, 40, [Lie.GREEN]):
                shots.append(self.shot(*found, self.pin, 2, club=PUTTER))
        return shots

    def at_the_pin(self, count: int) -> list[ShotInput]:
        """Chips and pitches from round the green, which meet the stick and the cup."""
        shots = []
        for _ in range(count):
            if found := self.near(self.pin, 60):
                club = self.rng.randrange(4, 16)
                shots.append(
                    self.shot(*found, self.pin, 2, club=club, accuracy_stop=0x30)
                )
        return shots

    def into(self, lie: int, count: int, **chosen) -> list[ShotInput]:
        """Full swings from short of a patch of `lie`, along the line to it."""
        shots = []
        for _ in range(count if lie in self.spots else 0):
            target = self.rng.choice(self.spots[lie])
            if found := self.near(target, 100):
                shots.append(self.shot(*found, target, 2, accuracy_stop=0x30, **chosen))
        return shots

    def out_of_bunkers(self, count: int) -> list[ShotInput]:
        """Shots from sand, whose lip can put the ball back."""
        return [
            self.shot(
                self.rng.choice(self.spots[Lie.BUNKER]), Lie.BUNKER, self.pin, 128
            )
            for _ in range(count if Lie.BUNKER in self.spots else 0)
        ]


def assert_native_matches(
    native: native_solver.Physics,
    ground: HoleGround,
    tables: PhysicsTables,
    shots: list[ShotInput],
    flag: Flag | None,
    scenes: list[PerspectiveScene | None] | None = None,
) -> list[Ball]:
    """Each shot's rest in both backends; the Python model's balls."""
    balls = []
    played = native.play(shots, flag, scenes=scenes)
    for i, (shot, actual) in enumerate(zip(shots, played, strict=True)):
        scene = None if scenes is None else scenes[i]
        ball = simulate(shot, ground, tables, flag=flag, scene=scene).ball
        assert actual == native_solver.Rest(
            ball.x,
            ball.y,
            ball.drop_x,
            ball.drop_y,
            ball.lie,
            ball.bunker_depth,
            ball.holed,
            int(ball.stopped),
        ), shot
        balls.append(ball)
    return balls


#: Holes that between them have water by the line of play, deep bunkers, sloped greens
#: and trees close to the tee.
FUZZED = [("us", 1), ("us", 7), ("us", 12), ("uk", 14), ("japan", 4), ("japan", 15)]


@pytest.mark.parametrize(("course", "number"), FUZZED)
def test_native_batches_match_python(library, rom, vanilla_courses, course, number):
    hole = HoleData()
    hole.load(vanilla_courses / course / f"hole_{number:02}.json")
    tables = PhysicsTables.from_rom(rom)
    ground = HoleGround(hole, TerrainTables.from_rom(rom))
    native = native_solver.Physics(library, tables, ground, ground.bottom_y)
    flag = Flag.for_pin(hole, 0)
    make = ShotMaker(ground, flag, f"{course} {number}")

    anywhere = make.anywhere(300)
    assert_native_matches(native, ground, tables, anywhere[:60], None)
    skimming = {"club": 0, "hi_lo": -1, "swing_speed": 2}
    balls = assert_native_matches(
        native,
        ground,
        tables,
        anywhere
        + make.putts(400)
        + make.at_the_pin(1200)
        + make.into(Lie.WATER, 400, **skimming)
        + make.into(Lie.BUNKER, 600)
        + make.out_of_bunkers(300),
        flag,
    )
    assert any(ball.holed for ball in balls)

    builder = ShotScenes(ground, SceneTables.from_rom(rom), flag)
    scenes = []
    shots = []
    for shot in make.anywhere(300):
        prepared, scene = builder.prepare(shot)
        shots.append(prepared)
        scenes.append(scene)
    balls = assert_native_matches(native, ground, tables, shots, flag, scenes)
    assert any(ball.tree_hit for ball in balls)


def test_native_pitch_off_the_flagstick_matches_python(library, rom, vanilla_courses):
    """A pitch that first meets the stick at the near edge of its window, which about
    one random shot in 80,000 does."""
    hole = HoleData()
    hole.load(vanilla_courses / "uk" / "hole_04.json")
    tables = PhysicsTables.from_rom(rom)
    ground = HoleGround(hole, TerrainTables.from_rom(rom))
    native = native_solver.Physics(library, tables, ground, ground.bottom_y)
    shot = ShotInput(
        club=9,
        swing_speed=1,
        power_stop=36,
        accuracy_stop=58,
        spin=Spin.BACK_2,
        aim=237,
        rng_state=13474,
        x=69,
        y=94,
        x_fraction=220,
        y_fraction=22,
        frames_to_impact=52,
    )
    balls = [
        ball
        for pin in range(4)
        for ball in assert_native_matches(
            native, ground, tables, [shot], Flag.for_pin(hole, pin)
        )
    ]
    assert any(ball.flagstick and ball.holed for ball in balls)


@pytest.mark.parametrize("lie", [LIE_CLASSES[0], LIE_CLASSES[-1]])
def test_native_uniform_table_matches_python(library, rom, lie):
    tables = PhysicsTables.from_rom(rom)
    actual = _build_part((tables, lie, PUTTER, library))
    reference = _build_part((tables, lie, PUTTER, None))
    assert actual[:3] == reference[:3]
    np.testing.assert_array_equal(actual[3], reference[3])


def test_solver_outcomes_include_the_uk14_tee_trees(library, vanilla_courses):
    path = vanilla_courses / "uk" / "hole_14.json"
    skill = Skill.scaled(1)
    options = (str(ROOT / "nes_open_us.nes"), str(path), 0, None, skill)
    clear = _make_context(*options)
    reference = _make_context(*options, scene_trees=True)
    native = _make_context(*options, native_library=library, scene_trees=True)
    start_tee = reference.ground.hole.metadata["tee"]
    tee = Position(start_tee["x"], start_tee["y"])
    intent = Intent(0, 8, 0, swing_speed=2, hi_lo=1)
    before = outcomes(intent, tee, clear.hole, (0, 0), skill)
    after = outcomes(intent, tee, reference.hole, (0, 0), skill)
    assert after == outcomes(intent, tee, native.hole, (0, 0), skill)
    assert sum(r.position.y * p for r, p in after.items()) > (
        sum(r.position.y * p for r, p in before.items()) + 60
    )

    scenes = reference.hole.scenes
    assert scenes is not None
    shot = ShotInput(0, x=tee.x, y=tee.y, aim=0, rng_state=0x2468)
    for start in (shot, replace(shot, rng_state=0x1643)):
        expected = build_scene(
            scenes.ground, scenes.tables, tee.x, tee.y, 0, scenes.flag, start.rng_state
        )
        assert expected.rng_draws > 0
        prepared, scene = scenes.prepare(start)
        assert scene is not None and scene.memory == expected.scene.memory
        assert prepared.rng_state == expected.rng_state
        assert scenes.prepare(replace(start, club=2, power_stop=23))[1] is scene

    clear_shot = replace(shot, scene_aim=160)
    cached_shot, cached_scene = scenes.prepare(clear_shot)
    another = replace(clear_shot, rng_state=0x1643)
    assert cached_shot == clear_shot
    assert scenes.prepare(another) == (another, cached_scene)
