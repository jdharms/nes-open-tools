"""Checked-in Markdown pages served by the randomizer website.

A page is either one Markdown file directly under the pages directory, or a collection:
a directory there holding an `_index.md` with the page's frontmatter and an optional
intro, and one Markdown file per entry, each shown as a card, newest date first.

A page whose frontmatter gives a `version` is versioned: the site shows the version and
the SHA-256 of the page's Markdown body under it, and `versions.toml` in the pages
directory must record that hash under that version, so the text cannot change without a
new version (ADR 0043). `golf-site-page-version` prints and records the hashes.
"""

import hashlib
import re
import tomllib
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from markdown_it import MarkdownIt
from markupsafe import Markup

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE / "content" / "pages"
FRONTMATTER_DELIMITER = "+++"
FIELDS = frozenset({"title", "nav_title", "order", "enabled", "listed", "version"})
ENTRY_FIELDS = frozenset({"title", "date", "summary", "enabled"})
INDEX_NAME = "_index.md"
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
DEFAULT_ORDER = 100
DEFAULT_ENABLED = True
DEFAULT_LISTED = True
#: the versions of every versioned page and the hash of each, beside the pages
VERSIONS_NAME = "versions.toml"
VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)*")


class PageError(ValueError):
    """A malformed page or page catalog."""


@dataclass(frozen=True)
class PageEntry:
    """One card of a collection page; its slug is the card's anchor id."""

    slug: str
    title: str
    date: date
    body_html: Markup
    #: one plain line saying what the entry is about, or None (ADR 0031)
    summary: str | None = None


@dataclass(frozen=True)
class ContentPage:
    slug: str
    title: str
    nav_title: str
    order: int
    enabled: bool
    listed: bool
    #: the page's body, or a collection's intro above its cards
    body_html: Markup
    collection: bool = False
    #: a collection's enabled entries, newest first
    entries: tuple[PageEntry, ...] = ()
    #: a versioned page's version, from its frontmatter, and the hash of its body
    version: str | None = None
    content_hash: str | None = None

    @property
    def newest(self) -> PageEntry | None:
        """A collection's newest enabled entry; None for a page or an empty collection."""
        return self.entries[0] if self.entries else None


@dataclass(frozen=True)
class PageCatalog:
    """The Markdown pages known to the site, including disabled ones."""

    pages: tuple[ContentPage, ...]

    @classmethod
    def load(cls, directory: Path = PAGES_DIR) -> "PageCatalog":
        """Load and validate every page and collection directly under ``directory``, and
        check every versioned page's hash against the directory's ``versions.toml``."""
        if not directory.is_dir():
            raise PageError(f"page directory does not exist: {directory}")
        recorded = load_versions(directory / VERSIONS_NAME)

        pages: list[ContentPage] = []
        for path in sorted(directory.iterdir()):
            if path.is_dir():
                pages.append(_load_collection(directory, path))
            elif path.suffix == ".md":
                pages.append(_load_page(directory, path))

        slugs = [page.slug for page in pages]
        duplicates = sorted({slug for slug in slugs if slugs.count(slug) > 1})
        if duplicates:
            raise PageError(
                f"both a page file and a collection directory are named {duplicates}"
            )
        for page in pages:
            if page.version is None:
                continue
            known = recorded.get(page.slug, {}).get(page.version)
            if known is None:
                raise PageError(
                    f"{page.slug}: version {page.version} is not recorded in "
                    f"{VERSIONS_NAME}; golf-site-page-version record {page.slug}"
                )
            if known != page.content_hash:
                raise PageError(
                    f"{page.slug}: the text has changed since version {page.version} "
                    f"was recorded; give it a new version"
                )
        return cls(tuple(pages))

    def get(self, slug: str) -> ContentPage | None:
        """Return an enabled page by slug; disabled and unknown pages are absent."""
        return next((page for page in self.enabled if page.slug == slug), None)

    @property
    def enabled(self) -> tuple[ContentPage, ...]:
        """Every enabled page, listed or not, in catalog order."""
        return tuple(page for page in self.pages if page.enabled)

    @property
    def listed(self) -> tuple[ContentPage, ...]:
        """Enabled pages that should appear in navigation, in display order."""
        return tuple(
            sorted(
                (page for page in self.pages if page.enabled and page.listed),
                key=lambda page: (page.order, page.nav_title.casefold(), page.slug),
            )
        )


def content_hash(body: str) -> str:
    """The SHA-256, as hex, of a page's Markdown body: everything after the line that
    closes its frontmatter, as UTF-8 with LF line endings."""
    return hashlib.sha256(body.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def page_version(path: Path) -> tuple[str | None, str]:
    """A page file's frontmatter version, None if it is not versioned, and the hash of
    its body."""
    metadata, body = _read(path.name, path, FIELDS)
    version = metadata.get("version")
    if version is not None and not (
        isinstance(version, str) and VERSION.fullmatch(version)
    ):
        raise PageError(f'{path.name}: version must be a string such as "1.0"')
    return version, content_hash(body)


def load_versions(path: Path) -> dict[str, dict[str, str]]:
    """``versions.toml``: each versioned page's slug, then each version's hash. A missing
    file records nothing."""
    if not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as problem:
        raise PageError(f"{path.name}: invalid TOML: {problem}") from None
    for slug, versions in data.items():
        if not isinstance(versions, dict):
            raise PageError(f"{path.name}: {slug} must be a table of version = hash")
        hashes = list(versions.values())
        for version, digest in versions.items():
            if not VERSION.fullmatch(version):
                raise PageError(f"{path.name}: {slug} version {version!r} is malformed")
            if not (isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
                raise PageError(f"{path.name}: {slug} {version} needs a SHA-256 hash")
            if hashes.count(digest) > 1:
                raise PageError(f"{path.name}: {slug} records one text as two versions")
    return data


def save_versions(path: Path, versions: dict[str, dict[str, str]]) -> None:
    """Write ``versions.toml``, pages by slug and each page's versions in the order they
    were recorded."""
    blocks = [
        f"[{slug}]\n"
        + "".join(f'"{version}" = "{digest}"\n' for version, digest in table.items())
        for slug, table in sorted(versions.items())
    ]
    header = (
        "# The SHA-256 of each version of each versioned page's Markdown body, which the\n"
        "# site refuses to start without (server/pages.py, ADR 0043). Append only: a\n"
        "# recorded hash is never changed. golf-site-page-version record writes it.\n\n"
    )
    path.write_text(header + "\n".join(blocks), encoding="utf-8")


def _render(body: str) -> Markup:
    renderer = MarkdownIt("commonmark", {"html": False}).enable("table")
    return Markup(renderer.render(body))


def _read(name: str, path: Path, fields: frozenset[str]) -> tuple[dict, str]:
    """A file's validated frontmatter table and its Markdown body."""
    frontmatter, body = _split_frontmatter(name, path.read_text(encoding="utf-8"))
    try:
        metadata = tomllib.loads(frontmatter)
    except tomllib.TOMLDecodeError as problem:
        raise PageError(f"{name}: invalid TOML frontmatter: {problem}") from None

    extra = metadata.keys() - fields
    if extra:
        raise PageError(f"{name}: unknown frontmatter fields: {sorted(extra)}")
    return metadata, body


def _split_frontmatter(name: str, source: str) -> tuple[str, str]:
    lines = source.splitlines(keepends=True)
    if not lines or lines[0].strip() != FRONTMATTER_DELIMITER:
        raise PageError(f"{name}: first line must be {FRONTMATTER_DELIMITER!r}")
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == FRONTMATTER_DELIMITER:
            return "".join(lines[1:index]), "".join(lines[index + 1 :])
    raise PageError(f"{name}: missing closing {FRONTMATTER_DELIMITER!r}")


def _string_field(
    name: str, metadata: dict, field: str, default: str | None = None
) -> str:
    value = metadata.get(field, default)
    if not isinstance(value, str) or not value.strip():
        raise PageError(f"{name}: {field} must be a nonempty string")
    return value.strip()


def _optional_string_field(name: str, metadata: dict, field: str) -> str | None:
    """A string field that may be absent or empty, either of which is None."""
    value = metadata.get(field, "")
    if not isinstance(value, str):
        raise PageError(f"{name}: {field} must be a string")
    return value.strip() or None


def _bool_field(name: str, metadata: dict, field: str, default: bool) -> bool:
    value = metadata.get(field, default)
    if type(value) is not bool:
        raise PageError(f"{name}: {field} must be a boolean")
    return value


def _check_slug(name: str, stem: str, what: str) -> None:
    if not SLUG.fullmatch(stem):
        raise PageError(
            f"{name}: {what} must contain only lowercase letters, digits, and hyphens"
        )


def _load_page(root: Path, path: Path, slug: str | None = None) -> ContentPage:
    """A page file, or with ``slug`` a collection's ``_index.md``."""
    name = path.relative_to(root).as_posix()
    if slug is None:
        _check_slug(name, path.stem, "filename")
        slug = path.stem
    metadata, body = _read(name, path, FIELDS)

    title = _string_field(name, metadata, "title")
    nav_title = _string_field(name, metadata, "nav_title", title)
    order = metadata.get("order", DEFAULT_ORDER)
    if type(order) is not int:
        raise PageError(f"{name}: order must be an integer")
    enabled = _bool_field(name, metadata, "enabled", DEFAULT_ENABLED)
    listed = _bool_field(name, metadata, "listed", DEFAULT_LISTED)
    if listed and not enabled:
        raise PageError(f"{name}: a disabled page cannot be listed")
    version = metadata.get("version")
    if version is not None:
        if path.name == INDEX_NAME:
            raise PageError(f"{name}: a collection cannot be versioned")
        if not (isinstance(version, str) and VERSION.fullmatch(version)):
            raise PageError(f'{name}: version must be a string such as "1.0"')

    return ContentPage(
        slug=slug,
        title=title,
        nav_title=nav_title,
        order=order,
        enabled=enabled,
        listed=listed,
        body_html=_render(body),
        version=version,
        content_hash=content_hash(body) if version is not None else None,
    )


def _load_collection(root: Path, directory: Path) -> ContentPage:
    _check_slug(directory.name, directory.name, "directory name")
    index = directory / INDEX_NAME
    if not index.is_file():
        raise PageError(f"{directory.name}: a collection needs {INDEX_NAME}")

    entries: list[tuple[PageEntry, bool]] = []
    for path in sorted(directory.iterdir()):
        name = path.relative_to(root).as_posix()
        if path.is_dir():
            raise PageError(f"{name}: collections cannot contain directories")
        if path.suffix != ".md" or path.name == INDEX_NAME:
            continue
        entries.append(_load_entry(name, path))

    visible = sorted(
        (entry for entry, enabled in entries if enabled),
        key=lambda entry: (entry.date, entry.slug),
        reverse=True,
    )
    page = _load_page(root, index, slug=directory.name)
    return replace(page, collection=True, entries=tuple(visible))


def _load_entry(name: str, path: Path) -> tuple[PageEntry, bool]:
    """An entry and whether it is enabled; disabled entries are validated all the same."""
    _check_slug(name, path.stem, "filename")
    metadata, body = _read(name, path, ENTRY_FIELDS)
    title = _string_field(name, metadata, "title")
    # A TOML datetime loads as a datetime, which is also a date.
    when = metadata.get("date")
    if type(when) is not date:
        raise PageError(f"{name}: date must be a TOML date such as 2026-10-01")
    summary = _optional_string_field(name, metadata, "summary")
    enabled = _bool_field(name, metadata, "enabled", DEFAULT_ENABLED)
    return PageEntry(path.stem, title, when, _render(body), summary), enabled
