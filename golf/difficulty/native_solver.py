"""Build and load the optional Rust kernels used by the difficulty workers."""

import ctypes as ct
import shutil
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import NamedTuple

import numpy as np

from golf.physics.perspective import PerspectiveScene
from golf.physics.shot import MAX_FRAMES, Flag
from golf.physics.state import Ground, ShotInput, Terrain, UniformGround
from golf.physics.tables import PhysicsTables


def build(directory: Path) -> Path:
    cargo = shutil.which("cargo")
    if cargo is None:
        raise RuntimeError("the native solver requires Cargo")
    manifest = Path(__file__).with_name("native") / "Cargo.toml"
    target = directory.resolve()
    subprocess.run(
        [
            cargo,
            "build",
            "--release",
            "--locked",
            "--offline",
            "--manifest-path",
            str(manifest),
            "--target-dir",
            str(target),
        ],
        check=True,
    )
    for name in (
        "libgolf_difficulty.so",
        "libgolf_difficulty.dylib",
        "golf_difficulty.dll",
    ):
        library = target / "release" / name
        if library.is_file():
            return library
    raise RuntimeError(f"Cargo did not produce the solver library in {target}")


class _Aim(ct.Structure):
    _fields_ = [
        ("base", ct.c_size_t),
        ("sin", ct.c_float),
        ("cos", ct.c_float),
        ("near_sin", ct.c_double),
        ("near_cos", ct.c_double),
    ]


class _NearRest(ct.Structure):
    _fields_ = [
        ("intent", ct.c_size_t),
        ("across", ct.c_double),
        ("along", ct.c_double),
    ]


class _Screen(ct.Structure):
    _fields_ = [
        ("width", ct.c_size_t),
        ("height", ct.c_size_t),
        ("x", ct.c_float),
        ("y", ct.c_float),
        ("penalty", ct.c_float),
    ]


class _Scatter(ct.Structure):
    _fields_ = [
        ("width", ct.c_size_t),
        ("height", ct.c_size_t),
        ("x", ct.c_double),
        ("y", ct.c_double),
        ("penalty", ct.c_double),
    ]


@cache
def _load(path: str) -> ct.CDLL:
    lib = ct.CDLL(path)
    lib.score_landings.restype = None
    lib.score_landings.argtypes = [
        ct.POINTER(_Screen),
        ct.c_void_p,
        ct.POINTER(_Aim),
        ct.c_size_t,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_size_t,
        ct.POINTER(_NearRest),
        ct.c_size_t,
        ct.c_void_p,
        ct.c_void_p,
    ]
    lib.sweep_values.restype = ct.c_bool
    lib.sweep_values.argtypes = [
        ct.c_size_t,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_size_t,
        ct.c_double,
    ]
    lib.simulate_shots.restype = ct.c_bool
    lib.simulate_shots.argtypes = [
        ct.c_void_p,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_uint32,
        ct.c_void_p,
    ]
    lib.score_putts.restype = None
    lib.score_putts.argtypes = [
        ct.c_void_p,
        ct.c_size_t,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
    ]
    lib.scatter_terms.restype = None
    lib.scatter_terms.argtypes = [
        ct.POINTER(_Scatter),
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
    ]
    return lib


@cache
def _aims(columns: tuple[int, ...]):
    aims = np.array(columns)
    singles = aims.astype(np.float32)
    base = np.rint(singles / 32).astype(int) % 8
    angle = singles * 2 * np.pi / 256
    precise = aims * 2 * np.pi / 256
    return (_Aim * len(aims))(
        *(
            _Aim(*row)
            for row in zip(
                base,
                np.sin(angle),
                np.cos(angle),
                np.sin(precise),
                np.cos(precise),
                strict=True,
            )
        )
    )


def score_landings(
    path: str,
    values: np.ndarray,
    x: int,
    y: int,
    here: float,
    aims: np.ndarray,
    rests: np.ndarray,
    usable: np.ndarray,
    near: np.ndarray,
    corrections: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    values = np.ascontiguousarray(values, dtype=np.float32)
    rests = np.ascontiguousarray(rests, dtype=np.float32)
    usable = np.ascontiguousarray(usable, dtype=np.uint8)
    count = len(usable)
    if rests.shape != (count, 8, 2):
        raise ValueError("native screen requires eight landing offsets per intent")
    height, width = values.shape
    nearby = (_NearRest * len(near))(
        *(
            _NearRest(int(index), *rest)
            for index, rest in zip(near, corrections, strict=True)
        )
    )
    scores = np.empty(count, dtype=np.float32)
    chosen = np.empty(count, dtype=np.uintp)
    _load(path).score_landings(
        ct.byref(_Screen(width, height, x, y, 1 + here)),
        values.ctypes.data,
        _aims(tuple(int(aim) for aim in aims)),
        len(aims),
        rests.ctypes.data,
        usable.ctypes.data,
        count,
        nearby,
        len(near),
        scores.ctypes.data,
        chosen.ctypes.data,
    )
    return scores, chosen


def score_scatter(
    path: str,
    values: np.ndarray,
    x: int,
    y: int,
    here: float,
    rows: np.ndarray,
    rotation: tuple[np.ndarray, np.ndarray],
    weights: np.ndarray,
) -> np.ndarray:
    values = np.ascontiguousarray(values, dtype=np.float64)
    height, width = values.shape
    sin, cos = (np.ascontiguousarray(axis, dtype=np.float64) for axis in rotation)
    weights = np.ascontiguousarray(weights, dtype=np.float64)
    rows = np.ascontiguousarray(rows, dtype=np.float64)
    aims, turns, _ = sin.shape
    if not len(rows):
        return np.zeros(aims)
    if (
        cos.shape != sin.shape
        or weights.size != turns
        or rows.ndim != 2
        or rows.shape[1] != 3
    ):
        raise ValueError("invalid scatter offsets or aim weights")
    terms = np.empty((aims, turns, len(rows)))
    _load(path).scatter_terms(
        ct.byref(_Scatter(width, height, x, y, 1 + here)),
        values.ctypes.data,
        sin.ctypes.data,
        cos.ctypes.data,
        weights.ctypes.data,
        aims,
        turns,
        rows.ctypes.data,
        len(rows),
        terms.ctypes.data,
    )
    # Preserve NumPy's summation order when intents have equal or near-equal costs.
    return terms.sum(axis=(1, 2))


Key = tuple[int, int, int]


class ValueGraph:
    """Dense state indices and flat transition rows for a series of sweeps."""

    def __init__(
        self,
        path: str,
        order: Sequence[Key],
        outcomes: Iterable[Iterable[Iterable[tuple[Key | None, int, float]]]],
        expected: Mapping[Key, float],
    ):
        self._lib = _load(path)
        indices = {key: index for index, key in enumerate(order)}
        self.outside: list[Key] = []
        offsets = [0]
        actions = []
        edges = []
        for own, rows in zip(order, outcomes, strict=True):
            for row in rows:
                begin = len(edges)
                cost = stay = 0.0
                for key, strokes, probability in row:
                    cost += probability * strokes
                    if key == own:
                        stay += probability
                    elif key is not None:
                        target = indices.get(key)
                        if target is None:
                            target = indices[key] = len(indices)
                            self.outside.append(key)
                        edges.append((target, probability))
                actions.append((begin, len(edges), cost, 1.0 - stay))
            offsets.append(len(actions))
        self._states = len(order)
        self._offsets = np.array(offsets, dtype=np.uintp)
        self._actions = np.array(
            actions, dtype=np.dtype("uintp,uintp,float64,float64", align=True)
        )
        self._edges = np.array(edges, dtype=np.dtype("uintp,float64", align=True))
        self.values = np.empty(len(indices), dtype=np.float64)
        self.values[: self._states] = [expected[key] for key in order]

    def sweep(self, outside: Iterable[float], sweeps: int, tolerance: float) -> bool:
        self.values[self._states :] = list(outside)
        return self._lib.sweep_values(
            self._states,
            self._offsets.ctypes.data,
            self._actions.ctypes.data,
            self._edges.ctypes.data,
            self.values.ctypes.data,
            len(self.values),
            sweeps,
            tolerance,
        )


class GreenScorer:
    """Reuse sparse press and aim weights throughout a solve."""

    def __init__(
        self,
        path: str,
        power: Sequence[np.ndarray],
        aim: Sequence[tuple[int, float]],
        first: int,
        count: int,
    ):
        self._lib = _load(path)
        self._aims = count
        self._presses = max(len(rows) for rows in power)
        offsets = [0]
        weights = []
        for rows in power:
            for i in range(self._presses):
                if i < len(rows):
                    weights.extend(
                        (j, weight) for j, weight in enumerate(rows[i]) if weight
                    )
                offsets.append(len(weights))
        weight_type = np.dtype("uintp,float64", align=True)
        self._aim = np.array(
            [(first + error, mass) for error, mass in aim], weight_type
        )
        self._weights = np.array(weights, weight_type)
        self._offsets = np.array(offsets, dtype=np.uintp)

    def score(self, costs: np.ndarray) -> np.ndarray:
        pixels, speeds, stops, columns = costs.shape
        if (speeds, stops) != (3, 49):
            raise ValueError("native green solver requires three speeds and 49 stops")
        costs = np.ascontiguousarray(costs, dtype=np.float64)
        values = np.empty((pixels, speeds, self._presses, self._aims))
        self._lib.score_putts(
            costs.ctypes.data,
            pixels,
            columns,
            self._aim.ctypes.data,
            len(self._aim),
            self._aims,
            self._offsets.ctypes.data,
            self._weights.ctypes.data,
            self._presses,
            values.ctypes.data,
        )
        return values


# The order and widths in these buffers match the repr(C) structs in physics.rs.
_TABLES = (
    "trig",
    "club_loft",
    "penalty_to_first_bounce",
    "club_distance",
    "putter_distance",
    "putter_distance_off_green",
    "rough_penalty_wood",
    "rough_penalty_iron",
    "rough_variance",
    "swing_speed_power",
    "bunker_penalty_wood",
    "bunker_penalty_iron",
    "bunker_variance",
    "club_forgiveness",
    "timing_power",
    "club_hi_lo",
    "landing_kick",
    "bunker_plug_first",
    "bunker_plug_second",
    "cup_top",
    "cup_bottom",
)
_SHOT = np.dtype(
    "uint32,uint32,uint16,uint16,uint8,uint8,uint8,uint8,int8,uint8,uint8,uint8"
)
_SCENE = np.dtype("uintp,uint8", align=True)
_REST = np.dtype("uint32,uint32,uint32,uint32,uint8,uint8,uint8,uint8")
_TERRAIN = np.dtype("uint32,uint32,uint8,uint8,uint8,uint8")


class Rest(NamedTuple):
    x: int
    y: int
    drop_x: int
    drop_y: int
    lie: int
    bunker_depth: int
    holed: int
    stopped: int


def _terrain(t: Terrain) -> tuple[int, int, int, int, int, int]:
    mask = t.in_green_box | t.tree_trunk << 1 | t.tree_edge << 2
    return t.slope.x, t.slope.y, int(t.lie), t.rough_depth, t.green_flags, mask


class Physics:
    """The solver's calm shot model, with or without a cup."""

    def __init__(
        self, path: str, tables: PhysicsTables, ground: Ground, height: int = 0
    ):
        self._lib = _load(path)
        self._tables = ct.create_string_buffer(
            b"".join(getattr(tables, name) for name in _TABLES)
        )
        self._height = height
        self._ground = ground
        self._uniform = (
            np.array([_terrain(ground.terrain)], dtype=_TERRAIN)
            if isinstance(ground, UniformGround)
            else None
        )

    @property
    def pixels(self) -> np.ndarray:
        """Pack the terrain only in workers that actually simulate shots."""
        pixels = getattr(self, "_pixels", None)
        if pixels is None:
            self._pixels = pixels = np.fromiter(
                (
                    _terrain(self._ground.classify(x, 0, y, 0))
                    for y in range(self._height)
                    for x in range(176)
                ),
                dtype=_TERRAIN,
                count=self._height * 176,
            )
        return pixels

    def play(
        self,
        shots: Sequence[ShotInput],
        flag: Flag | None,
        launch: Terrain | None = None,
        scenes: Sequence[PerspectiveScene | None] | None = None,
    ) -> list[Rest]:
        if not shots:
            return []
        if any(shot.wind_speed for shot in shots):
            raise ValueError("native physics expects calm shots")
        if scenes is not None and len(scenes) != len(shots):
            raise ValueError("scene list must match the batch of shots")
        scene_inputs = None
        buffers = {}
        if (scenes is not None and any(scenes)) or any(
            shot.scene_aim is not None for shot in shots
        ):
            if scenes is None:
                scenes = [None] * len(shots)
            for scene in dict.fromkeys(scenes):
                if scene is not None:
                    if len(scene.memory) != 0x10000:
                        raise ValueError("native physics requires a 64 KiB scene image")
                    buffers[scene] = ct.c_ubyte.from_buffer(scene.memory)
            scene_inputs = np.array(
                [
                    (
                        ct.addressof(buffers[scene]) if scene is not None else 0,
                        shot.aim if shot.scene_aim is None else shot.scene_aim,
                    )
                    for shot, scene in zip(shots, scenes, strict=True)
                ],
                dtype=_SCENE,
            )
        inputs = np.fromiter(
            (
                (
                    shot.start_x,
                    shot.start_y,
                    shot.frames_to_impact,
                    shot.rng_state,
                    shot.club,
                    shot.swing_speed,
                    shot.power_stop,
                    shot.accuracy_stop,
                    shot.hi_lo,
                    shot.spin,
                    shot.aim,
                    shot.bunker_depth,
                )
                for shot in shots
            ),
            dtype=_SHOT,
            count=len(shots),
        )
        rests = np.empty(len(shots), dtype=_REST)
        pin = 0xFFFFFFFF if flag is None else flag.y << 16 | flag.x
        terrain = (
            None if launch is None else np.array([_terrain(launch)], dtype=_TERRAIN)
        )
        valid = self._lib.simulate_shots(
            self._tables,
            self.pixels.ctypes.data,
            self._height,
            None if self._uniform is None else self._uniform.ctypes.data,
            None if terrain is None else terrain.ctypes.data,
            inputs.ctypes.data,
            len(shots),
            None if scene_inputs is None else scene_inputs.ctypes.data_as(ct.c_void_p),
            pin,
            rests.ctypes.data,
        )
        # The exported bytearray buffers keep the scene memory alive across the call.
        buffers.clear()
        if not valid:
            raise ValueError("native shot input falls outside the ROM table ranges")
        results = [Rest(*row) for row in rests.tolist()]
        if not all(rest.stopped for rest in results):
            raise RuntimeError(f"shot still moving after {MAX_FRAMES} frames")
        return results
