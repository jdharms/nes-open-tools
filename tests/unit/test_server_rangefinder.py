"""Unit tests for server/rangefinder.py: the community holes in the rangefinder."""

from pathlib import Path
from typing import Any

import pytest

from golf.randomizer import community as community_module
from golf.randomizer.authors import Authors
from golf.randomizer.catalog import VANILLA, Catalog
from golf.randomizer.community import publish_course, publish_hole, withdraw_lineage
from golf.randomizer.curation import CurationSnapshot, HoleCuration
from golf.rendering.hole_renders import HoleRender, HoleRenders
from golf.rendering.rangefinder import RENDER_VERSION
from server.rangefinder import community_courses
from tests.unit.test_community import hole

AUTHORS = Authors({"pinesfan": "Pines Fan", "zed": "Zed", "a_friend": "A Friend"})


class StubRenders(HoleRenders):
    """Names the renders a hole would have, and renders nothing."""

    def __init__(self):
        super().__init__(Path("unused"))
        self.asked = []

    def ensure(self, content_hash: str, pin: int, hole: dict[str, Any]) -> HoleRender:
        self.asked.append((content_hash, pin))
        return HoleRender(
            f"variants/{content_hash}/main_pin_{pin}.png",
            f"variants/{content_hash}/green.png",
            f"variants/{content_hash}/green_flag_{pin}.png",
            100,
            200,
        )


@pytest.fixture(autouse=True)
def transforms_run(monkeypatch):
    monkeypatch.setattr(community_module, "transform_problems", lambda hole: [])


@pytest.fixture
def catalog(tmp_path) -> Catalog:
    root = tmp_path / "catalog"
    root.mkdir()
    catalog = Catalog(version=1)

    def loose(number, author, lineage):
        nonlocal catalog
        made = hole(number, author)
        publication = publish_hole(catalog, made, lineage, root=root, authors=AUTHORS)
        publication.write(root / "holes.json")
        catalog = publication.catalog

    loose(19, "zed", "zed/beach")
    loose(20, "zed", "zed/alpine")
    loose(21, "pinesfan", "pinesfan/island_green")
    loose(22, "pinesfan", "pinesfan/gone")
    catalog = withdraw_lineage(catalog, "pinesfan/gone")
    holes = {number: hole(number, None) for number in range(1, 19)}
    publication = publish_course(
        catalog,
        holes,
        "georgia_pines",
        root=root,
        authors=AUTHORS,
        name="Georgia Pines",
        author="pinesfan",
    )
    publication.write(root / "holes.json")
    return publication.catalog


CURATION = CurationSnapshot(
    {
        "zed/beach": HoleCuration(display_name="The Beach"),
        "zed/alpine": HoleCuration(display_name="alpine"),
        "pinesfan/island_green": HoleCuration(display_name="Island Green"),
    }
)


def test_courses_then_authors_each_in_their_own_group(catalog):
    courses = community_courses(catalog, CURATION, AUTHORS, StubRenders(), "/data")
    assert list(courses) == [
        "community-course-georgia_pines",
        "community-author-pinesfan",
        "community-author-zed",
    ]
    course = courses["community-course-georgia_pines"]
    assert (course["name"], course["group_kind"]) == (
        "Georgia Pines",
        "community_courses",
    )
    assert [h["number"] for h in course["holes"]] == list(range(1, 19))
    assert "name" not in course["holes"][0] and "slug" not in course["holes"][0]
    author = courses["community-author-zed"]
    assert (author["name"], author["group_kind"]) == ("Zed", "community")


def test_loose_holes_go_by_name_and_withdrawn_ones_are_gone(catalog):
    courses = community_courses(catalog, CURATION, AUTHORS, StubRenders(), "/data")
    zed = courses["community-author-zed"]["holes"]
    assert [(h["number"], h["name"]) for h in zed] == [(1, "alpine"), (2, "The Beach")]
    assert [h["slug"] for h in zed] == ["alpine", "beach"]
    pinesfan = courses["community-author-pinesfan"]["holes"]
    assert [h["name"] for h in pinesfan] == ["Island Green"]


def test_a_hole_has_four_pins_and_no_stroke_index(catalog):
    renders = StubRenders()
    courses = community_courses(catalog, CURATION, AUTHORS, renders, "/data")
    [shown] = courses["community-author-pinesfan"]["holes"]
    entry = catalog["pinesfan/island_green"]
    assert shown["stroke_index"] is None
    assert (shown["par"], shown["distance"]) == (entry.par, entry.distance)
    assert shown["image"] == (
        f"/data/variants/{entry.content_hash}/main_pin_0.png?v={RENDER_VERSION}"
    )
    assert len(shown["flag_images"]) == 4
    assert {pin for digest, pin in renders.asked if digest == entry.content_hash} == {
        0,
        1,
        2,
        3,
    }


def test_no_community_holes_add_no_courses():
    renders = StubRenders()
    catalog = Catalog.load()
    vanilla = Catalog(
        catalog.version,
        {
            hole_id: entry
            for hole_id, entry in catalog.entries.items()
            if entry.kind == VANILLA
        },
    )
    assert community_courses(vanilla, CURATION, AUTHORS, renders, "/d") == {}
