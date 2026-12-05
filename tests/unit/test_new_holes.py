"""The new community holes: their tag, the dated list beside it, and golf-community new."""

import datetime
import json
import subprocess
import sys
from pathlib import Path

import pytest

from golf.randomizer import community as community_module
from golf.randomizer.catalog import Catalog, CatalogError
from golf.randomizer.curation import NEW_TAG, CurationSnapshot, HoleCuration
from golf.randomizer.new_holes import (
    NewHoles,
    NewHolesError,
    check_new_holes,
    mark_new,
    unmark_new,
)
from tests.unit.test_community import (
    LINEAGE,
    NAMED,
    hole,
    publish,
)

ROOT = Path(__file__).resolve().parents[2]
OTHER = "pinesfan/long_carry"
MONDAY = datetime.date(2026, 12, 7)
FRIDAY = datetime.date(2026, 12, 11)


@pytest.fixture(autouse=True)
def transforms_run(monkeypatch):
    """Made-up holes are not holes a transform can read (as in test_community)."""
    monkeypatch.setattr(community_module, "transform_problems", lambda hole: [])


@pytest.fixture
def index(tmp_path):
    path = tmp_path / "catalog" / "holes.json"
    path.parent.mkdir()
    Catalog(version=1).save(path)
    return path


@pytest.fixture
def catalog(index):
    publish(index, hole(1))
    return publish(index, hole(2), OTHER)


def test_marking_tags_the_hole_and_lists_it_under_the_date(catalog):
    curation, new = mark_new(catalog, NAMED, NewHoles(), [LINEAGE], MONDAY)
    assert curation.for_hole(LINEAGE) == HoleCuration(
        tags=frozenset({NEW_TAG}), display_name="Island Green"
    )
    assert new.dates == {LINEAGE: MONDAY}
    assert check_new_holes(catalog, curation, new) == []


def test_rolling_off_clears_the_tag_and_keeps_the_rest_of_the_record(catalog):
    curation, new = mark_new(catalog, NAMED, NewHoles(), [LINEAGE], MONDAY)
    curation, new = unmark_new(curation, new, [LINEAGE])
    assert curation.for_hole(LINEAGE) == NAMED.for_hole(LINEAGE)
    assert len(new) == 0
    with pytest.raises(NewHolesError, match="not on the new holes list"):
        unmark_new(curation, new, [LINEAGE])


def test_the_list_runs_oldest_first_and_round_trips(catalog, tmp_path):
    _, new = mark_new(catalog, NAMED, NewHoles(), [OTHER], FRIDAY)
    _, new = mark_new(catalog, NAMED, new, [LINEAGE], MONDAY)
    assert new.oldest_first() == [LINEAGE, OTHER]
    path = tmp_path / "new_holes.json"
    new.save(path)
    assert list(json.loads(path.read_text())["new"]) == [LINEAGE, OTHER]
    assert NewHoles.load(path) == new


def test_marking_refuses_a_hole_already_new_or_not_a_community_hole(catalog):
    _, new = mark_new(catalog, NAMED, NewHoles(), [LINEAGE], MONDAY)
    with pytest.raises(NewHolesError, match="new already, since 2026-12-07"):
        mark_new(catalog, NAMED, new, [LINEAGE], FRIDAY)
    with pytest.raises(NewHolesError, match="not a community hole"):
        mark_new(Catalog.load(), NAMED, NewHoles(), ["nes_us/01"], MONDAY)
    with pytest.raises(CatalogError, match="not in the catalog"):
        mark_new(catalog, NAMED, NewHoles(), ["pinesfan/nothing"], MONDAY)


def test_check_reports_every_disagreement(catalog):
    tagged = CurationSnapshot({LINEAGE: HoleCuration(tags=frozenset({NEW_TAG}))})
    assert check_new_holes(catalog, tagged, NewHoles()) == [
        f"{LINEAGE}: tagged new but not on the new holes list"
    ]
    listed = NewHoles({OTHER: MONDAY})
    assert check_new_holes(catalog, CurationSnapshot(), listed) == [
        f"{OTHER}: on the new holes list but not tagged new"
    ]
    vanilla = CurationSnapshot({"nes_us/01": HoleCuration(tags=frozenset({NEW_TAG}))})
    assert check_new_holes(catalog, vanilla, NewHoles({"nes_us/01": MONDAY})) == [
        "nes_us/01: new, but not in the catalog"
    ]
    assert (
        "only community holes can be"
        in check_new_holes(Catalog.load(), vanilla, NewHoles({"nes_us/01": MONDAY}))[0]
    )


@pytest.mark.parametrize(
    "data",
    [{}, {"new": []}, {"new": {"Bad": "2026-12-07"}}, {"new": {LINEAGE: "soon"}}],
)
def test_refuses_a_malformed_list(data):
    with pytest.raises(NewHolesError):
        NewHoles.from_json(data)


def test_the_checked_in_tags_and_list_agree():
    assert (
        check_new_holes(Catalog.load(), CurationSnapshot.load(), NewHoles.load()) == []
    )


def test_the_cli_adds_lists_and_rolls_off(catalog, index, tmp_path):
    curation, new = tmp_path / "curation.json", tmp_path / "new_holes.json"
    NAMED.save(curation)
    NewHoles().save(new)
    paths = ["--catalog", index, "--curation", curation, "--new-holes", new]

    def run(*args):
        completed = subprocess.run(
            [sys.executable, "-m", "tools.data.community", *map(str, paths), *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr
        return completed.stdout

    assert "would write" in run("new", "add", LINEAGE, "--dry-run")
    assert len(NewHoles.load(new)) == 0
    run("new", "add", OTHER, "--date", "2026-12-11")
    run("new", "add", LINEAGE, "--date", "2026-12-07")
    listed = run("new", "list").splitlines()
    assert listed[0].startswith(f"2026-12-07  {LINEAGE}")
    assert "Island Green" in listed[0]
    assert listed[-1] == "2 new holes, oldest first: 1 par 4, 1 par 5"
    run("new", "remove", LINEAGE)
    assert NewHoles.load(new).dates == {OTHER: FRIDAY}
    assert NEW_TAG not in CurationSnapshot.load(curation).for_hole(LINEAGE).tags
