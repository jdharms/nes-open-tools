"""A seed's yardage book: the rangefinder's metadata for its 18 holes as the seed plays them.

The book shows each hole with its transforms applied, at the seed's pin, with the wind of
its tee shot and the seed's rated stroke index. Every hole is read from `hole_data`, where the seed's build left it
(ADR 0021, ADR 0024), so the book needs neither the catalog nor the hole store. The images
are a cache (`golf/rendering/hole_renders.py`): `server/prerender.py` fills it in the
background once a seed is stored, and a book renders whatever its holes still lack.

Each hole also says where it comes from, for Stream Mode's header
(`docs/stream_mode.md`): a vanilla hole its ROM, course and number, any other its
author and the name curation gives it now, as the seed page shows them.

The wind after the tee shot is left out on purpose: every later swing's wind follows from
the manifest too, but a book that showed it would decide the tee shot.
"""

from typing import Any

from golf.core.rng import predict_hole
from golf.randomizer.authors import Authors
from golf.randomizer.curation import CurationSnapshot
from golf.randomizer.manifest import Slot, StoredSlot
from golf.randomizer.wind import compass
from golf.rendering.hole_renders import HoleRender, HoleRenders
from golf.rendering.rangefinder import RENDER_VERSION

from .db import Database
from .ratings import seed_stroke_indexes
from .seeds import SeedHole, SeedRow, load_hole_data, load_seed_holes
from .static_files import VERSION_PARAM
from .views import COURSE_NAMES

#: the book's one course, as the rangefinder's metadata keys it
COURSE = "seed"


def tee_wind(slot: Slot | StoredSlot) -> tuple[int, int]:
    """The (direction, speed) the game shows for the hole's first swing.

    The wind slot advances one step a swing from the hole's wind seed
    (`docs/seeded_wind.md`), so every player's tee shot has this wind.
    """
    return predict_hole(slot.wind_seed, swings=1, anchors=slot.wind).winds[0]


def hole_source(
    hole: SeedHole, curation: CurationSnapshot, authors: Authors
) -> dict[str, Any]:
    """Where the hole comes from: a vanilla hole's ROM id, course name and number, or
    any other's author and display name (None when curation gives it none)."""
    rom, course = hole.source_rom, hole.source_course
    if rom is not None and course is not None and hole.source_hole is not None:
        return {
            "rom": rom,
            "course": COURSE_NAMES.get((rom, course), course),
            "hole": hole.source_hole,
        }
    return {
        "author": authors.name_for(hole.author),
        "name": curation.for_hole(hole.hole_id).display_name,
    }


def render_hole(
    db: Database, renders: HoleRenders, hole: SeedHole
) -> tuple[dict[str, Any], HoleRender]:
    """The seed's hole as built, and its renders at the seed's pin, made if missing."""
    data = load_hole_data(db, hole.data_hash)
    return data, renders.ensure(hole.data_hash, hole.pin_index, data)


def yardage_book(
    db: Database,
    row: SeedRow,
    renders: HoleRenders,
    data_url: str,
    curation: CurationSnapshot,
    authors: Authors,
) -> dict[str, Any]:
    """The seed's rangefinder metadata, rendering whatever its holes still lack.

    `data_url` is where the rangefinder directory is served; `curation` and `authors`
    name each hole's source.
    """

    def url(path: str) -> str:
        # A render's path holds its hole's content hash, so with the renderer's version
        # the URL names its bytes, and the static mount serves it as immutable.
        return f"{data_url}/{path}?{VERSION_PARAM}={RENDER_VERSION}"

    course = row.manifest.course
    # the seed's rated ranking, which its ROM's scorecard shows; None while it is unrated
    stroke_indexes = seed_stroke_indexes(db, row.id) or (None,) * len(course.holes)
    holes = []
    for hole, slot, stroke_index in zip(
        load_seed_holes(db, row.id), course.holes, stroke_indexes, strict=True
    ):
        data, render = render_hole(db, renders, hole)
        direction, speed = tee_wind(slot)
        holes.append(
            {
                "number": hole.position,
                "par": hole.par,
                "distance": data["distance"],
                "stroke_index": stroke_index,
                "image": url(render.main),
                "width": render.width,
                "height": render.height,
                "green_image": url(render.green),
                # one pin, so the green shows it and has no other to change to
                "flag_images": [url(render.flag)],
                "wind": {
                    "direction": direction,
                    "compass": compass(direction),
                    "speed": speed,
                },
                "source": hole_source(hole, curation, authors),
            }
        )
    return {"courses": {COURSE: {"name": " ".join(course.magic_words), "holes": holes}}}
