"""Unit tests for building a generation pool from the catalog and curation."""

from golf.randomizer.catalog import (
    COMMUNITY,
    DERIVED,
    JP_ROM,
    US_ROM,
    Catalog,
    CatalogEntry,
    CommunityCourse,
    DerivedSource,
    FileSource,
    HoleId,
    RomSource,
)
from golf.randomizer.curation import CurationSnapshot
from golf.randomizer.manifest import Settings, canonical_include, mode_rules
from golf.randomizer.pool import build_pool


def entry(
    hole_id: str,
    par: int = 4,
    rom: str | None = US_ROM,
    withdrawn: bool = False,
    author: str = "Test",
) -> CatalogEntry:
    source = (
        FileSource("community/hole.json")
        if rom is None
        else RomSource(rom, "course", 1)
    )
    return CatalogEntry(
        HoleId.parse(hole_id), source, "0" * 64, par, 400, author, withdrawn
    )


def catalog(*entries: CatalogEntry) -> Catalog:
    return Catalog(1, {item.id: item for item in entries})


def pool_keys(pool) -> dict[str, list[str]]:
    return {
        family.key: [str(member.id) for member in family.members]
        for family in pool.families
    }


def test_draws_only_the_newest_version_of_a_lineage():
    pool = build_pool(
        catalog(entry("a/one"), entry("a/one@2")), CurationSnapshot(), Settings()
    )
    assert pool_keys(pool) == {"a/one": ["a/one@2"]}


def test_skips_withdrawn_newest_and_lineages_out_of_the_default_pool():
    holes = catalog(
        entry("a/one"),
        entry("a/one@2", withdrawn=True),
        entry("a/two"),
        entry("a/three"),
    )
    curation = CurationSnapshot.from_json({"a/two": {"default_pool": False}})
    assert pool_keys(build_pool(holes, curation, Settings())) == {
        "a/three": ["a/three"]
    }


def derived(hole_id: str, base: CatalogEntry, par: int = 3) -> CatalogEntry:
    return CatalogEntry(
        HoleId.parse(hole_id),
        DerivedSource(base, "derived/hole.json"),
        "1" * 64,
        par,
        190,
        "Test",
    )


def test_a_derived_hole_is_drawn_only_when_its_kind_is_included():
    base = entry("nes_us/12", par=5)
    jp_base = entry("jp_uk/03", par=5, rom=JP_ROM)
    holes = catalog(
        base,
        jp_base,
        derived("jdharms/nes_us_12_short", base),
        derived("jdharms/jp_uk_03_short", jp_base),
        entry("dharms/cliffside", rom=None),
    )
    vanilla = {"jp_uk/03": ["jp_uk/03"], "nes_us/12": ["nes_us/12"]}
    assert pool_keys(build_pool(holes, CurationSnapshot(), Settings())) == vanilla
    with_derived = Settings(include=frozenset({DERIVED}))
    assert pool_keys(build_pool(holes, CurationSnapshot(), with_derived)) == vanilla | {
        "jdharms/jp_uk_03_short": ["jdharms/jp_uk_03_short"],
        "jdharms/nes_us_12_short": ["jdharms/nes_us_12_short"],
    }
    # a derived hole needs its base's ROM
    us_only = Settings(include=frozenset({DERIVED}), sources=frozenset({US_ROM}))
    assert pool_keys(build_pool(holes, CurationSnapshot(), us_only)) == {
        "jdharms/nes_us_12_short": ["jdharms/nes_us_12_short"],
        "nes_us/12": ["nes_us/12"],
    }
    # a derived hole's source is its base's, and including derived holes adds none
    # from a source the settings leave out
    community = Settings(include=frozenset({DERIVED}), sources=frozenset({COMMUNITY}))
    assert pool_keys(build_pool(holes, CurationSnapshot(), community)) == {
        "dharms/cliffside": ["dharms/cliffside"]
    }


def test_a_derived_hole_shares_its_bases_family_and_takes_tags():
    base = entry("nes_us/12", par=5)
    holes = catalog(base, derived("jdharms/nes_us_12_short", base))
    curation = CurationSnapshot.from_json(
        {
            "nes_us/12": {"family": "nes_us_12"},
            "jdharms/nes_us_12_short": {"family": "nes_us_12", "tags": ["short"]},
        }
    )
    included = Settings(include=frozenset({DERIVED}))
    pool = build_pool(holes, curation, included)
    assert pool_keys(pool) == {"nes_us_12": ["jdharms/nes_us_12_short", "nes_us/12"]}
    assert pool.families[0].pars == {3, 5}
    no_short = Settings(include=frozenset({DERIVED}), exclude_tags=frozenset({"short"}))
    assert pool_keys(build_pool(holes, curation, no_short)) == {
        "nes_us_12": ["nes_us/12"]
    }


def test_filters_by_source_and_draws_community_holes_only_as_a_source():
    holes = catalog(
        entry("nes_us/01"),
        entry("jp_uk/01", rom=JP_ROM),
        entry("dharms/cliffside", rom=None),
    )
    assert pool_keys(build_pool(holes, CurationSnapshot(), Settings())) == {
        "jp_uk/01": ["jp_uk/01"],
        "nes_us/01": ["nes_us/01"],
    }
    us_only = build_pool(
        holes, CurationSnapshot(), Settings(sources=frozenset({US_ROM}))
    )
    assert pool_keys(us_only) == {"nes_us/01": ["nes_us/01"]}
    with_community = Settings(sources=frozenset({US_ROM, COMMUNITY}))
    assert pool_keys(build_pool(holes, CurationSnapshot(), with_community)) == {
        "dharms/cliffside": ["dharms/cliffside"],
        "nes_us/01": ["nes_us/01"],
    }
    community_only = Settings(sources=frozenset({COMMUNITY}))
    assert pool_keys(build_pool(holes, CurationSnapshot(), community_only)) == {
        "dharms/cliffside": ["dharms/cliffside"]
    }


def test_excludes_tagged_holes():
    holes = catalog(entry("a/one"), entry("a/two"))
    curation = CurationSnapshot.from_json({"a/one": {"tags": ["expert", "dogleg"]}})
    pool = build_pool(holes, curation, Settings(exclude_tags=frozenset({"expert"})))
    assert pool_keys(pool) == {"a/two": ["a/two"]}


def test_groups_families_unless_repeats_are_allowed():
    holes = catalog(
        entry("nes_uk/01"), entry("jp_japan/01", rom=JP_ROM), entry("nes_us/02")
    )
    curation = CurationSnapshot.from_json(
        {"nes_uk/01": {"family": "uk1"}, "jp_japan/01": {"family": "uk1"}}
    )
    assert pool_keys(build_pool(holes, curation, Settings())) == {
        "nes_us/02": ["nes_us/02"],
        "uk1": ["jp_japan/01", "nes_uk/01"],
    }
    repeats = build_pool(holes, curation, Settings(allow_family_repeats=True))
    assert set(pool_keys(repeats)) == {"nes_uk/01", "jp_japan/01", "nes_us/02"}


def test_family_pars_and_members_by_par():
    holes = catalog(entry("a/long", par=5), entry("a/short", par=3))
    curation = CurationSnapshot.from_json(
        {"a/long": {"family": "f"}, "a/short": {"family": "f"}}
    )
    (family,) = build_pool(holes, curation, Settings()).families
    assert family.pars == {3, 5}
    assert [str(member.id) for member in family.with_par(3)] == ["a/short"]


def course_catalog() -> Catalog:
    """A pitch-and-putt course out of the default pool, a loose hole and a vanilla one."""
    entries = [
        *(entry(f"pnp/{n:02d}", 3, rom=None, author="c0007") for n in range(1, 19)),
        entry("c0007/the_ridge", rom=None, author="c0007"),
        entry("c0004/the_otter", rom=None, author="c0004"),
        entry("nes_us/01"),
    ]
    return Catalog(
        1,
        {item.id: item for item in entries},
        {"pnp": CommunityCourse("Pitch and Putt", "c0007")},
    )


def pnp_curation(**extra) -> CurationSnapshot:
    return CurationSnapshot.from_json(
        {
            f"pnp/{n:02d}": {"default_pool": False, "tags": ["pitch_and_putt"]} | extra
            for n in range(1, 19)
        }
    )


ALL_SOURCES = frozenset({US_ROM, COMMUNITY})


def test_holes_out_of_the_default_pool_are_drawn_only_when_included():
    holes, curation = course_catalog(), pnp_curation()
    default = pool_keys(build_pool(holes, curation, Settings(sources=ALL_SOURCES)))
    assert set(default) == {"c0004/the_otter", "c0007/the_ridge", "nes_us/01"}
    for selector in (
        {"tag": "pitch_and_putt"},
        {"course": "pnp"},
        {"kind": "community", "author": "c0007"},
    ):
        settings = Settings(sources=ALL_SOURCES, include=canonical_include([selector]))
        keys = set(pool_keys(build_pool(holes, curation, settings)))
        assert keys == set(default) | {f"pnp/{n:02d}" for n in range(1, 19)}
    one = Settings(
        sources=ALL_SOURCES,
        include=canonical_include([{"lineage": ["pnp/07", "pnp/08"]}]),
    )
    assert set(pool_keys(build_pool(holes, curation, one))) == set(default) | {
        "pnp/07",
        "pnp/08",
    }


def test_an_excluded_tag_wins_over_an_include():
    settings = Settings(
        sources=ALL_SOURCES,
        include=canonical_include([{"author": "c0007"}]),
        exclude_tags=frozenset({"pitch_and_putt"}),
    )
    pool = build_pool(course_catalog(), pnp_curation(), settings)
    assert set(pool_keys(pool)) == {
        "c0004/the_otter",
        "c0007/the_ridge",
        "nes_us/01",
    }


def test_an_include_adds_holes_only_from_the_sources():
    settings = Settings(
        sources=frozenset({US_ROM}), include=canonical_include([{"course": "pnp"}])
    )
    pool = build_pool(course_catalog(), pnp_curation(), settings)
    assert set(pool_keys(pool)) == {"nes_us/01"}


def test_a_course_mode_plays_its_course_whatever_curation_says():
    settings = Settings(
        sources=frozenset({COMMUNITY}),
        constraints=mode_rules({"rule": "vanilla_course", "course": "pnp"}, None),
        exclude_tags=frozenset({"pitch_and_putt"}),
    )
    pool = build_pool(course_catalog(), pnp_curation(), settings)
    assert set(pool_keys(pool)) == {
        "c0004/the_otter",
        "c0007/the_ridge",
        *(f"pnp/{n:02d}" for n in range(1, 19)),
    }
    assert pool.places[HoleId.parse("pnp/07")] == ("pnp", 7)
    assert HoleId.parse("c0007/the_ridge") not in pool.places


def test_a_course_mode_brings_in_no_hole_derived_from_its_course():
    base = entry("nes_us/12", par=5)
    holes = catalog(base, derived("jdharms/nes_us_12_short", base))
    settings = Settings(
        constraints=mode_rules({"rule": "vanilla_course", "course": "nes_us"}, None)
    )
    pool = build_pool(holes, CurationSnapshot(), settings)
    assert pool_keys(pool) == {"nes_us/12": ["nes_us/12"]}
    assert pool.places[HoleId.parse("nes_us/12")] == ("nes_us", 1)
