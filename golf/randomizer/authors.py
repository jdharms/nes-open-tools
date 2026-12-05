"""
The author registry: who community holes are credited to, by a slug that never changes.

A community hole's catalog entry, and a community course's listing, credit an author by
slug (`pinesfan`), never by a display name, since a name can change and a seed stores the
credit it was built with (ADR 0024). The registry maps each slug to the name the site
shows, which jdharms sets and may change at any time without touching the catalog or a
stored seed. Pairing an author with a site account is the site's business
(`server/author_accounts.py`). See docs/community_holes.md and ADR 0041.
"""

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .catalog import OWNER_PATTERN, REPO_ROOT, VANILLA_OWNERS, CatalogError

DEFAULT_AUTHORS = REPO_ROOT / "data" / "catalog" / "authors.json"


class AuthorError(CatalogError):
    """A malformed registry, or a credit naming an author it does not list."""


@dataclass(frozen=True)
class Authors:
    """Display names by author slug."""

    names: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self):
        for slug, name in self.names.items():
            if not OWNER_PATTERN.fullmatch(slug):
                raise AuthorError(f"author {slug!r} must match {OWNER_PATTERN.pattern}")
            if slug in VANILLA_OWNERS:
                raise AuthorError(f"author {slug!r} names a vanilla course")
            if not (isinstance(name, str) and name.strip()):
                raise AuthorError(f"author {slug}: name must be a non-empty string")

    @classmethod
    def load(cls, path: Path = DEFAULT_AUTHORS) -> "Authors":
        return cls.from_json(json.loads(Path(path).read_text()))

    @classmethod
    def from_json(cls, data: object) -> "Authors":
        if not (isinstance(data, dict) and set(data) == {"authors"}):
            raise AuthorError("the author registry needs exactly an 'authors' object")
        authors = data["authors"]
        if not isinstance(authors, dict):
            raise AuthorError("'authors' must be an object of slug to record")
        names = {}
        for slug, record in authors.items():
            if not (isinstance(record, dict) and set(record) == {"name"}):
                raise AuthorError(f"author {slug}: needs exactly 'name'")
            names[slug] = record["name"]
        return cls(names)

    def to_json(self) -> dict:
        return {
            "authors": {slug: {"name": self.names[slug]} for slug in sorted(self.names)}
        }

    def save(self, path: Path = DEFAULT_AUTHORS) -> None:
        Path(path).write_text(json.dumps(self.to_json(), indent=2) + "\n")

    def __contains__(self, slug: object) -> bool:
        return slug in self.names

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(self.names))

    def __len__(self) -> int:
        return len(self.names)

    def name_for(self, credit: str) -> str:
        """The name to show for a stored credit: the registered author's name, or the
        credit itself for anyone the registry does not list, such as Nintendo."""
        return self.names.get(credit, credit)

    def require(self, slug: str, what: str) -> None:
        """Raise AuthorError unless `slug` is a registered author."""
        if slug not in self.names:
            raise AuthorError(
                f"{what}: {slug!r} is not in the author registry; add it to "
                f"{DEFAULT_AUTHORS.relative_to(REPO_ROOT)} first"
            )
