"""The rangefinder's metadata: the vanilla courses `golf-rehydrate` rendered, and the
community holes as published.

The vanilla courses come from the metadata file beside their renders
(`golf/rendering/rangefinder.py`), whose paths are made absolute under `data_url`. The
community holes come from the catalog: each lineage's newest live version, untransformed,
rendered the first time the rangefinder asks for it (`golf/rendering/hole_renders.py`),
as a yardage book's holes are. A community course is one entry, its holes by number; the
loose holes are one entry per credited author, each hole by its curation display name
and carrying its lineage's slug, which the rangefinder's permalink uses in place of the
hole's number, since adding a hole renumbers its author's others. Neither shows a stroke
index. See docs/community_holes.md.

A vanilla course also carries the id of the ROM it comes from, which Stream Mode
(`docs/stream_mode.md`) names the game by.
"""

import json
from pathlib import Path
from typing import Any

from golf.randomizer.authors import Authors
from golf.randomizer.catalog import (
    COMMUNITY,
    JP_ROM,
    US_ROM,
    Catalog,
    CatalogEntry,
    HoleStore,
    canonical_json,
)
from golf.randomizer.curation import CurationSnapshot
from golf.rendering.hole_renders import HoleRenders
from golf.rendering.rangefinder import (
    MARIO_OPEN_GROUP,
    METADATA,
    NES_OPEN_GROUP,
    PINS,
    RENDER_VERSION,
)

from .static_files import VERSION_PARAM

#: what the script labels each community group's header by (`rangefinder.script.group_*`)
COMMUNITY_COURSES_GROUP = "community_courses"
COMMUNITY_GROUP = "community"
#: a community course's and an author's ids in the metadata, which a permalink carries
COURSE_PREFIX = "community-course-"
AUTHOR_PREFIX = "community-author-"
#: the ROM each vanilla group's courses come from
GROUP_ROMS = {NES_OPEN_GROUP: US_ROM, MARIO_OPEN_GROUP: JP_ROM}


def vanilla_courses(rangefinder_dir: Path, data_url: str) -> dict[str, Any]:
    """The rendered vanilla courses, with their paths under `data_url`; none when the
    renders are missing, as in tests."""
    path = Path(rangefinder_dir) / METADATA
    if not path.is_file():
        return {}
    courses = json.loads(path.read_text())["courses"]
    for course in courses.values():
        course["rom"] = GROUP_ROMS[course["group"]]
        for hole in course["holes"]:
            hole["image"] = f"{data_url}/{hole['image']}"
            hole["green_image"] = f"{data_url}/{hole['green_image']}"
            hole["flag_images"] = [f"{data_url}/{p}" for p in hole["flag_images"]]
    return courses


def _hole(
    entry: CatalogEntry,
    number: int,
    renders: HoleRenders,
    store: HoleStore,
    data_url: str,
    name: str | None = None,
) -> dict[str, Any]:
    """A hole's metadata; a loose hole, given its `name`, also carries its slug."""

    def url(path: str) -> str:
        return f"{data_url}/{path}?{VERSION_PARAM}={RENDER_VERSION}"

    data = json.loads(canonical_json(store.load(entry)))
    pins = [renders.ensure(entry.content_hash, pin, data) for pin in range(PINS)]
    hole: dict[str, Any] = {
        "number": number,
        "par": entry.par,
        "distance": entry.distance,
        # a community hole is ranked on no course of its own
        "stroke_index": None,
        "image": url(pins[0].main),
        "width": pins[0].width,
        "height": pins[0].height,
        "green_image": url(pins[0].green),
        "flag_images": [url(render.flag) for render in pins],
    }
    if name is not None:
        hole["name"] = name
        hole["slug"] = entry.id.lineage.split("/")[1]
    return hole


def community_courses(
    catalog: Catalog,
    curation: CurationSnapshot,
    authors: Authors,
    renders: HoleRenders,
    data_url: str,
) -> dict[str, Any]:
    """The community courses, then each author's loose holes, by name."""
    store = HoleStore()
    by_course: dict[str, list[CatalogEntry]] = {}
    by_author: dict[str, list[CatalogEntry]] = {}
    for lineage, entry in catalog.newest().items():
        if entry.kind != COMMUNITY:
            continue
        owner = lineage.split("/")[0]
        if owner in catalog.courses:
            by_course.setdefault(owner, []).append(entry)
        else:
            by_author.setdefault(entry.author, []).append(entry)

    courses: dict[str, Any] = {}
    for slug in sorted(by_course, key=lambda slug: catalog.courses[slug].name):
        holes = sorted(by_course[slug], key=lambda entry: entry.id.lineage)
        courses[f"{COURSE_PREFIX}{slug}"] = {
            "name": catalog.courses[slug].name,
            "group_kind": COMMUNITY_COURSES_GROUP,
            "holes": [
                _hole(
                    entry, int(entry.id.lineage.split("/")[1]), renders, store, data_url
                )
                for entry in holes
            ],
        }

    def named(entry: CatalogEntry) -> str:
        return curation.for_hole(entry.id).display_name or entry.id.lineage

    for author in sorted(by_author, key=lambda slug: authors.name_for(slug).lower()):
        holes = sorted(by_author[author], key=lambda entry: named(entry).lower())
        courses[f"{AUTHOR_PREFIX}{author}"] = {
            "name": authors.name_for(author),
            "group_kind": COMMUNITY_GROUP,
            "holes": [
                _hole(entry, number, renders, store, data_url, named(entry))
                for number, entry in enumerate(holes, 1)
            ],
        }
    return courses
