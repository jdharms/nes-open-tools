"""
The new community holes: the ones tagged `new` in curation, which the `new_min` rule
counts (ADR 0042), and the dated list that says when each was tagged.

The tag is what generation reads; `data/catalog/new_holes.json` is the bookkeeping beside
it, so jdharms can roll the oldest off when a batch of new ones comes in. The two are
changed together by `golf-community new`, and `check_new_holes` reports any way they
disagree. Only community holes are new.
"""

import datetime
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from .catalog import COMMUNITY, LINEAGE_PATTERN, REPO_ROOT, Catalog, CatalogError
from .curation import NEW_TAG, CurationSnapshot

DEFAULT_NEW_HOLES = REPO_ROOT / "data" / "catalog" / "new_holes.json"


class NewHolesError(CatalogError):
    """A malformed list, or a hole that cannot be marked or unmarked new."""


@dataclass(frozen=True)
class NewHoles:
    """When each new hole was marked new, by lineage."""

    dates: Mapping[str, datetime.date] = field(default_factory=dict)

    def __post_init__(self):
        for lineage, date in self.dates.items():
            if not LINEAGE_PATTERN.fullmatch(lineage):
                raise NewHolesError(
                    f"{lineage!r} is not a lineage such as pinesfan/hole"
                )
            if not isinstance(date, datetime.date):
                raise NewHolesError(f"{lineage}: expected a date, got {date!r}")

    @classmethod
    def load(cls, path: Path = DEFAULT_NEW_HOLES) -> "NewHoles":
        return cls.from_json(json.loads(Path(path).read_text()))

    @classmethod
    def from_json(cls, data: object) -> "NewHoles":
        if not (isinstance(data, dict) and set(data) == {"new"}):
            raise NewHolesError("the new holes list needs exactly a 'new' object")
        listed = data["new"]
        if not isinstance(listed, dict):
            raise NewHolesError("'new' must be an object of lineage to date")
        dates = {}
        for lineage, text in listed.items():
            try:
                dates[lineage] = datetime.date.fromisoformat(text)
            except (TypeError, ValueError):
                raise NewHolesError(
                    f"{lineage}: expected a date as YYYY-MM-DD, got {text!r}"
                ) from None
        return cls(dates)

    def to_json(self) -> dict:
        return {
            "new": {
                lineage: self.dates[lineage].isoformat()
                for lineage in self.oldest_first()
            }
        }

    def save(self, path: Path = DEFAULT_NEW_HOLES) -> None:
        Path(path).write_text(json.dumps(self.to_json(), indent=2) + "\n")

    def oldest_first(self) -> list[str]:
        return sorted(self.dates, key=lambda lineage: (self.dates[lineage], lineage))

    def __contains__(self, lineage: object) -> bool:
        return lineage in self.dates

    def __len__(self) -> int:
        return len(self.dates)


def _community_lineage(catalog: Catalog, lineage: str) -> str:
    hole_id = catalog[lineage].id
    if catalog[hole_id].kind != COMMUNITY:
        raise NewHolesError(f"{hole_id.lineage} is not a community hole")
    return hole_id.lineage


def mark_new(
    catalog: Catalog,
    curation: CurationSnapshot,
    new_holes: NewHoles,
    lineages: Iterable[str],
    on: datetime.date,
) -> tuple[CurationSnapshot, NewHoles]:
    """Tag each lineage new and list it under `on`. Each must be a community hole with a
    live version that is not new already."""
    dates = dict(new_holes.dates)
    for given in lineages:
        lineage = _community_lineage(catalog, given)
        if lineage not in catalog.newest():
            raise NewHolesError(f"{lineage} has no live version")
        if lineage in dates:
            raise NewHolesError(f"{lineage} is new already, since {dates[lineage]}")
        record = curation.for_hole(lineage)
        curation = curation.with_record(
            lineage, replace(record, tags=record.tags | {NEW_TAG})
        )
        dates[lineage] = on
    return curation, NewHoles(dates)


def unmark_new(
    curation: CurationSnapshot, new_holes: NewHoles, lineages: Iterable[str]
) -> tuple[CurationSnapshot, NewHoles]:
    """Roll each lineage off: clear its tag and take it off the list."""
    dates = dict(new_holes.dates)
    for lineage in lineages:
        if lineage not in dates:
            raise NewHolesError(f"{lineage} is not on the new holes list")
        del dates[lineage]
        record = curation.for_hole(lineage)
        curation = curation.with_record(
            lineage, replace(record, tags=record.tags - {NEW_TAG})
        )
    return curation, NewHoles(dates)


def check_new_holes(
    catalog: Catalog, curation: CurationSnapshot, new_holes: NewHoles
) -> list[str]:
    """Every way the `new` tags and the list disagree, a new hole that is not a community
    hole, and a new hole with no live version left to draw."""
    tagged = {
        lineage for lineage, record in curation.holes.items() if NEW_TAG in record.tags
    }
    problems = [
        f"{lineage}: tagged {NEW_TAG} but not on the new holes list"
        for lineage in sorted(tagged - set(new_holes.dates))
    ]
    problems += [
        f"{lineage}: on the new holes list but not tagged {NEW_TAG}"
        for lineage in sorted(set(new_holes.dates) - tagged)
    ]
    newest = catalog.newest()
    for lineage in sorted(tagged | set(new_holes.dates)):
        try:
            entry = catalog[lineage]
        except CatalogError:
            problems.append(f"{lineage}: new, but not in the catalog")
            continue
        if entry.kind != COMMUNITY:
            problems.append(f"{lineage}: new, but only community holes can be")
        elif lineage not in newest:
            problems.append(
                f"{lineage}: new, but withdrawn (golf-community new remove {lineage})"
            )
    return problems
