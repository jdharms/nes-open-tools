"""
The pool: the holes a seed may draw, grouped into the families a draw chooses between.

A hole is in the pool when its lineage's newest version is live, its source is among the
settings' `sources` (ADR 0044), and either it is in the default pool or the settings'
`include` asks for it (ADR 0052); and it has none of the excluded tags. A hole is in the
default pool when it is original, not derived, and curation leaves `default_pool` alone.
`include` names kinds (`derived`) and selectors, by tag, author, course, kind or lineage,
so a hole curation leaves out of the default pool, or a derived hole, is added only when
a seed asks for it. An excluded tag wins over an include.

A course mode (`vanilla_course`) plays its course whole: its course's own holes are in
the pool whatever their `default_pool` and tags, so long as their source is among the
`sources`.

Holes a curator put in one family form one `Family`; every other hole is a family of its
own, and so is every hole when the settings allow family repeats. Generation draws a
family per slot and then a member of it, so a hole with a twin is no likelier than a hole
without one. The pool also names its expert holes, the ones curation tags `expert`, for
the rule that caps them, and the course and number each hole has on its course, for the
rules that ask. See docs/manifest.md.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from .catalog import DERIVED, Catalog, CatalogEntry, HoleId
from .curation import EXPERT_TAG, CurationSnapshot, HoleCuration
from .manifest import Settings, include_selectors
from .rules import VANILLA_COURSE


@dataclass(frozen=True)
class Family:
    key: str
    members: tuple[CatalogEntry, ...]
    pars: frozenset[int] = field(init=False)

    def __post_init__(self):
        object.__setattr__(
            self, "pars", frozenset(member.par for member in self.members)
        )

    def with_par(self, par: int) -> tuple[CatalogEntry, ...]:
        return tuple(member for member in self.members if member.par == par)


@dataclass(frozen=True)
class Pool:
    """Families sorted by key, members sorted by id, so seeded draws are reproducible."""

    families: tuple[Family, ...]
    #: the pool's holes curation tags `expert`, which the `expert_cap` rule counts
    experts: frozenset[HoleId] = frozenset()
    #: the curation tags of each hole in the pool that has any, for the rules that read them
    tags: Mapping[HoleId, frozenset[str]] = field(default_factory=dict)
    #: the course each hole in the pool that has one is from, and its number there
    #: (`Catalog.course_of`, `Catalog.course_hole`)
    places: Mapping[HoleId, tuple[str, int]] = field(default_factory=dict)

    def families_with_par(self, par: int) -> int:
        return sum(par in family.pars for family in self.families)


def source_rom(entry: CatalogEntry) -> str | None:
    """The vanilla ROM a hole's data comes from, or None for a community hole."""
    return entry.rom


def _matches(
    selector: Mapping, entry: CatalogEntry, record: HoleCuration, course: str | None
) -> bool:
    """Whether a hole is one an `include` selector asks for: every field must match."""
    for name, wanted in selector.items():
        values = set(wanted if isinstance(wanted, list) else [wanted])
        if name == "tag":
            if not record.tags & values:
                return False
            continue
        value = {
            "author": entry.author,
            "course": course,
            "kind": entry.kind,
            "lineage": entry.id.lineage,
        }[name]
        if value not in values:
            return False
    return True


def build_pool(
    catalog: Catalog, curation: CurationSnapshot, settings: Settings
) -> Pool:
    groups: dict[str, list[CatalogEntry]] = {}
    experts = set()
    tags = {}
    places = {}
    selectors = include_selectors(settings.include)
    mode = settings.mode.to_json()
    played = mode["course"] if mode["rule"] == VANILLA_COURSE else None
    for lineage, entry in sorted(catalog.newest().items()):
        if entry.pool_source not in settings.sources:
            continue
        record = curation.for_hole(entry.id)
        course = catalog.course_of(entry)
        if played is None or course != played or entry.kind == DERIVED:
            default = record.default_pool and entry.kind != DERIVED
            if not default and not any(
                _matches(selector, entry, record, course) for selector in selectors
            ):
                continue
            if record.tags & settings.exclude_tags:
                continue
        key = (
            lineage
            if settings.allow_family_repeats or record.family is None
            else record.family
        )
        groups.setdefault(key, []).append(entry)
        if EXPERT_TAG in record.tags:
            experts.add(entry.id)
        if record.tags:
            tags[entry.id] = record.tags
        hole = catalog.course_hole(entry)
        if course is not None and hole is not None:
            places[entry.id] = (course, hole)
    return Pool(
        tuple(Family(key, tuple(members)) for key, members in sorted(groups.items())),
        frozenset(experts),
        tags,
        places,
    )
