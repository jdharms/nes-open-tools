"""Hole transforms: the names a manifest slot uses for rewrites of its hole.

A transform's name carries its version (`mirror@1`), and a transform that takes arguments
writes each after a colon (`hazards@2:35:1234`, a water percent and a seed). The rewrites themselves are plain hole
operations in `golf/algorithms/`; this module names them.

A golden test hashes every transform's output for the vanilla holes, as a regression
test: output that changes on purpose updates its digest, and needs a new transform
version only if what the transform means changed (ADR 0024, `docs/hole_transforms.md`).
A version can leave `TRANSFORMS` once nothing generates it: a stored seed's manifest is
read without checking its transform names.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from golf.algorithms import hazards
from golf.algorithms.forest_fill import ForestFillError
from golf.algorithms.mirror import MirrorError, mirror_hole
from golf.formats.hole_data import HoleData

from . import transform_cache

MAX_SEED = 0xFFFF_FFFF


class TransformError(ValueError):
    pass


@dataclass(frozen=True)
class Argument:
    """A whole number a transform takes, from 0 to `maximum`."""

    name: str
    maximum: int


SEED = Argument("seed", MAX_SEED)
WATER = Argument("water percent", 100)


@dataclass(frozen=True)
class Transform:
    #: what it does, for `golf-transform --list`
    summary: str
    #: (hole, *arguments) -> a new hole
    apply: Callable[..., HoleData]
    #: `apply` computed without `transform_cache`, which the cache's tests check every
    #: hit against; a transform that reads no cache passes `apply` again
    uncached: Callable[..., HoleData]
    #: what is written after the name, in order; a transform that rolls takes its seed last
    arguments: tuple[Argument, ...] = ()


def usage(name: str) -> str:
    """How a manifest writes the transform `name`: `hazards@2:<water percent>:<seed>`."""
    return name + "".join(f":<{a.name}>" for a in TRANSFORMS[name].arguments)


def examples(name: str, seeds: Iterable[int]) -> list[str]:
    """`name` written out under each of `seeds`, its other arguments at 0 and at their
    maximum, for checks that try every transform. One without a seed comes once each."""
    texts = [name]
    for argument in TRANSFORMS[name].arguments:
        values = tuple(seeds) if argument is SEED else (0, argument.maximum)
        texts = [f"{text}:{value}" for text in texts for value in values]
    return texts


def _hazards(style: Callable[..., hazards.Draw], cached: bool):
    def apply(hole: HoleData, *arguments: int) -> HoleData:
        *settings, seed = arguments
        groups = transform_cache.groups(hole) if cached else None
        return hazards.redraw_hazards(hole, seed, style(*settings), groups)

    return apply


def _hazard_style(
    summary: str, style: Callable[..., hazards.Draw], *arguments: Argument
) -> Transform:
    """A hazard redraw: `style` takes the values of `arguments` and gives the `Draw`."""
    return Transform(
        summary, _hazards(style, True), _hazards(style, False), (*arguments, SEED)
    )


#: every transform a manifest may name. A hazard style is its own transform rather than
#: an argument to one, so each style's versions move independently; a style's own numbers
#: are arguments (ADR 0053). What they compute
#: from the hole alone comes from `transform_cache`
TRANSFORMS: dict[str, Transform] = {
    "mirror@1": Transform(
        "flip the hole left to right",
        transform_cache.mirrored,
        mirror_hole,
    ),
    "hazards@2": _hazard_style(
        "make each bunker or water hazard water with the percent chance, otherwise sand",
        hazards.uniform,
        WATER,
    ),
    "hazards-weighted@1": _hazard_style(
        "flip each bunker or water hazard to the other kind, less likely the larger it is",
        lambda: hazards.weighted,
    ),
}


def _whole(text: str, maximum: int) -> bool:
    """Whether `text` is the one spelling of a whole number from 0 to `maximum`."""
    return text.isdecimal() and str(int(text)) == text and int(text) <= maximum


def parse_transform(text: str) -> Callable[[HoleData], HoleData]:
    """The transform `text` names, with its arguments bound."""
    name, *given = text.split(":")
    transform = TRANSFORMS.get(name)
    if transform is None:
        raise TransformError(f"unknown transform {text!r}")
    takes = transform.arguments
    if not takes and given:
        raise TransformError(f"{name} takes no arguments, got {text!r}")
    if len(given) != len(takes) or not all(
        _whole(value, argument.maximum)
        for value, argument in zip(given, takes, strict=True)
    ):
        what = " and ".join(f"a {a.name} from 0 to {a.maximum}" for a in takes)
        raise TransformError(
            f"{name} takes {what} without leading zeros, as {usage(name)}; got {text!r}"
        )
    arguments = [int(value) for value in given]

    def bound(hole: HoleData) -> HoleData:
        try:
            return transform.apply(hole, *arguments)
        except (MirrorError, ForestFillError) as problem:
            raise TransformError(f"{text}: {problem}") from None

    return bound


def apply_transforms(hole: HoleData, names: Iterable[str]) -> HoleData:
    """`hole` with each named transform applied in order."""
    for name in names:
        hole = parse_transform(name)(hole)
    return hole
