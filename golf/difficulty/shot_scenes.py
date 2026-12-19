"""Build the perspective scenes reused by a difficulty worker's shots."""

from collections import OrderedDict
from dataclasses import replace

from golf.physics.perspective import PerspectiveScene
from golf.physics.scene import BuiltScene, SceneTables, build_scene
from golf.physics.shot import Flag
from golf.physics.state import PUTTER, Lie, ShotInput
from golf.physics.terrain import HoleGround

SceneKey = tuple[int, int, int, int | None]


class ShotScenes:
    """A bounded cache of scenes for one hole and pin.

    The solver samples pre-scene RNG independently at each start. Every
    scene starts with blank WRAM and projection registers because solver
    states have no previous scene. The shot uses the RNG left by the builder.
    """

    def __init__(self, ground: HoleGround, tables: SceneTables, flag: Flag):
        self.ground = ground
        self.tables = tables
        self.flag = flag
        self._cache: OrderedDict[SceneKey, BuiltScene] = OrderedDict()

    def prepare(self, shot: ShotInput) -> tuple[ShotInput, PerspectiveScene | None]:
        """Return the launch input and the scene it collides with."""
        if (
            shot.club == PUTTER
            and self.ground.classify(
                shot.x, shot.x_fraction, shot.y, shot.y_fraction
            ).lie
            == Lie.GREEN
        ):
            return shot, None

        aim = shot.aim if shot.scene_aim is None else shot.scene_aim
        geometry = (shot.start_x, shot.start_y, aim)
        key = (*geometry, None)
        built = self._cache.get(key)
        if built is None:
            key = (*geometry, shot.rng_state)
            built = self._cache.get(key)
        if built is None:
            built = build_scene(
                self.ground,
                self.tables,
                shot.x,
                shot.y,
                aim,
                self.flag,
                shot.rng_state,
                shot.x_fraction,
                shot.y_fraction,
            )
            if not built.rng_draws:
                key = (*geometry, None)
            self._cache[key] = built
            if len(self._cache) > 512:
                self._cache.popitem(last=False)
        else:
            self._cache.move_to_end(key)

        if built.rng_draws:
            shot = replace(shot, rng_state=built.rng_state)
        return shot, built.scene
