"""
The hole catalog: every hole a randomizer seed can reference, under ids that never change.

No id is ever removed or given another hole. An entry binds an id to one hole's content,
through a content hash, and to its provenance. Nothing here steers generation: tags,
the default pool and families are curation (`golf.randomizer.curation`). A change that matters
to play is a new version of its lineage, `nes_uk/01@2`; anything else may be corrected in
place, since a seed keeps the holes it was built with (ADR 0024). See docs/catalog.md.

A hole has one of three kinds, read from its source: a vanilla hole is dumped from a ROM,
a derived hole is a vanilla hole with a delta applied (`golf.randomizer.delta`,
docs/derived_holes.md), and a community hole is a frozen hole file beside the index
(`golf.randomizer.community`, ADR 0027). A community course owns the lineages
`<course>/01`-`<course>/18`; every other owner is an author.

A seed's settings choose holes by a second property, the hole's pool source (ADR 0044):
the ROM a vanilla hole is dumped from, `community` for a community hole, and its base's
for a derived hole.
"""

import hashlib
import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from golf.core import jp_rom_utils, rom_utils
from golf.formats.hole_data import HoleData

from . import delta as hole_delta

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INDEX = REPO_ROOT / "data" / "catalog" / "holes.json"
DEFAULT_COURSES = REPO_ROOT / "courses"

US_ROM = "nes_open_us"
JP_ROM = "mario_open_jp"
VANILLA_AUTHOR = "Nintendo"

VANILLA = "vanilla"
DERIVED = "derived"
COMMUNITY = "community"
#: what a hole can be, by how the catalog stores it. A derived hole is in a pool only
#: when the seed's settings include its kind (ADR 0044)
KINDS = (VANILLA, DERIVED, COMMUNITY)

_SEGMENT = r"[a-z0-9_]+"
OWNER_PATTERN = re.compile(_SEGMENT)
LINEAGE_PATTERN = re.compile(rf"{_SEGMENT}/{_SEGMENT}")
_ID_PATTERN = re.compile(
    rf"(?P<lineage>{_SEGMENT}/{_SEGMENT})(?:@(?P<version>[1-9][0-9]*))?"
)

# HoleData.to_dict() keys whose values reach the ROM (see CoursePatch). `hole`, `author`
# and `_debug` do not; nor do terrain rows past `terrain.height`.
ROM_BOUND_KEYS = (
    "par",
    "distance",
    "handicap",
    "scroll_limit",
    "green",
    "tee",
    "flag_positions",
    "terrain",
    "attributes",
    "greens",
)


class CatalogError(Exception):
    """A malformed id or index, or hole data that does not match its catalog entry."""


@dataclass(frozen=True, order=True)
class HoleId:
    """A lineage and a version. `nes_uk/01` and `nes_uk/01@1` are the same id."""

    lineage: str
    version: int = 1

    def __post_init__(self):
        if not LINEAGE_PATTERN.fullmatch(self.lineage):
            raise CatalogError(
                f"bad hole lineage {self.lineage!r}: expected owner/slug"
            )
        if self.version < 1:
            raise CatalogError(f"bad hole version {self.version} for {self.lineage}")

    @classmethod
    def parse(cls, text: "HoleId | str") -> "HoleId":
        if isinstance(text, HoleId):
            return text
        match = _ID_PATTERN.fullmatch(text)
        if not match:
            raise CatalogError(
                f"bad hole id {text!r}: expected owner/slug or owner/slug@N"
            )
        return cls(match["lineage"], int(match["version"] or 1))

    def __str__(self) -> str:
        return self.lineage if self.version == 1 else f"{self.lineage}@{self.version}"


def canonical_dict(hole: HoleData) -> dict:
    """Everything about a hole that reaches the ROM, with terrain cut to its visible height."""
    data = hole.to_dict()
    canonical = {key: data[key] for key in ROM_BOUND_KEYS}
    canonical["terrain"] = {
        **data["terrain"],
        "rows": data["terrain"]["rows"][: hole.terrain_height],
    }
    return canonical


def canonical_json(hole: HoleData) -> bytes:
    """A hole's canonical dict as the JSON `content_hash` hashes.

    The site stores a transformed hole in this form (`server/seeds.py`), which the
    renderers read as they do a hole file.
    """
    return json.dumps(
        canonical_dict(hole), sort_keys=True, separators=(",", ":")
    ).encode()


def content_hash(hole: HoleData) -> str:
    """SHA-256 over the canonical form of everything about a hole that reaches the ROM."""
    return hashlib.sha256(canonical_json(hole)).hexdigest()


@dataclass(frozen=True)
class RomSource:
    """A vanilla hole: its ROM, the course directory name it dumps to, and its number."""

    rom: str
    course: str
    hole: int

    def to_json(self) -> dict:
        return {"rom": self.rom, "course": self.course, "hole": self.hole}


@dataclass(frozen=True)
class FileSource:
    """A community hole: a frozen hole JSON file, relative to `root`, the directory the
    catalog index is in, as a derived hole's delta is (ADR 0027)."""

    file: str
    root: Path = field(default=DEFAULT_INDEX.parent, compare=False, repr=False)

    @property
    def path(self) -> Path:
        return self.root / self.file

    def to_json(self) -> dict:
        return {"file": self.file}


@dataclass(frozen=True)
class DerivedSource:
    """A derived hole: a vanilla hole and the delta that changes it.

    `base` is the base's own catalog entry, so a derived entry resolves with nothing but
    itself, and names one version of the base. `delta` is the delta file,
    relative to `root`, the directory the catalog index is in.
    """

    base: "CatalogEntry"
    delta: str
    root: Path = field(default=DEFAULT_INDEX.parent, compare=False, repr=False)

    @property
    def path(self) -> Path:
        return self.root / self.delta

    def to_json(self) -> dict:
        return {"base": str(self.base.id), "delta": self.delta}


Source = RomSource | FileSource | DerivedSource

_DERIVED_KEYS = {"base", "delta"}


def _source_from_json(hole_id: str, data: dict, root: Path) -> RomSource | FileSource:
    if set(data) == {"rom", "course", "hole"}:
        return RomSource(data["rom"], data["course"], data["hole"])
    if set(data) == {"file"}:
        return FileSource(check_index_path(hole_id, data["file"], "file"), root)
    raise CatalogError(f"{hole_id}: unrecognized source {data!r}")


def check_index_path(hole_id: object, path: object, what: str) -> str:
    """A path as an index may write it: relative, and inside the index's directory."""
    if (
        not isinstance(path, str)
        or not path
        or Path(path).is_absolute()
        or ".." in Path(path).parts
        or "\\" in path
    ):
        raise CatalogError(
            f"{hole_id}: {what} must be a path under the catalog directory, got {path!r}"
        )
    return path


@dataclass(frozen=True)
class CatalogEntry:
    id: HoleId
    source: Source
    content_hash: str
    par: int
    distance: int
    author: str
    withdrawn: bool = False

    @property
    def kind(self) -> str:
        """One of `KINDS`."""
        if isinstance(self.source, RomSource):
            return VANILLA
        return DERIVED if isinstance(self.source, DerivedSource) else COMMUNITY

    @property
    def rom(self) -> str | None:
        """The vanilla ROM the hole's data comes from: its own, or its base's for a
        derived hole. None for a community hole, which needs no ROM."""
        source = self.source
        if isinstance(source, DerivedSource):
            return source.base.rom
        return source.rom if isinstance(source, RomSource) else None

    @property
    def pool_source(self) -> str:
        """The source a seed's settings choose the hole by (ADR 0044): the ROM its data
        comes from, or `COMMUNITY` when it comes from no ROM."""
        rom = self.rom
        return COMMUNITY if rom is None else rom

    @property
    def live(self) -> bool:
        """Whether the hole can still be built: neither it nor its base is withdrawn."""
        source = self.source
        return not self.withdrawn and not (
            isinstance(source, DerivedSource) and source.base.withdrawn
        )

    def to_json(self) -> dict:
        data = {
            "source": self.source.to_json(),
            "content_hash": self.content_hash,
            "par": self.par,
            "distance": self.distance,
            "author": self.author,
        }
        if self.withdrawn:
            data["withdrawn"] = True
        return data


_ENTRY_KEYS = {"source", "content_hash", "par", "distance", "author"}


def _entry_from_json(
    key: str, data: dict, bases: Mapping[HoleId, CatalogEntry], root: Path
) -> CatalogEntry:
    """An entry from the index. `bases` resolves a derived entry's base."""
    hole_id = HoleId.parse(key)
    if str(hole_id) != key:
        raise CatalogError(
            f"catalog key {key!r} is not canonical; write it as {hole_id}"
        )
    missing = _ENTRY_KEYS - set(data)
    unknown = set(data) - _ENTRY_KEYS - {"withdrawn"}
    if missing or unknown:
        raise CatalogError(
            f"{key}: missing fields {sorted(missing)}, unknown {sorted(unknown)}"
        )
    source = data["source"]
    if isinstance(source, dict) and set(source) == _DERIVED_KEYS:
        source = _derived_source(key, source, bases, root)
    else:
        source = _source_from_json(key, source, root)
    return CatalogEntry(
        id=hole_id,
        source=source,
        content_hash=data["content_hash"],
        par=data["par"],
        distance=data["distance"],
        author=data["author"],
        withdrawn=data.get("withdrawn", False),
    )


def _is_derived(data: object) -> bool:
    source = data.get("source") if isinstance(data, dict) else None
    return isinstance(source, dict) and set(source) == _DERIVED_KEYS


def _derived_source(
    key: str, data: dict, bases: Mapping[HoleId, CatalogEntry], root: Path
) -> DerivedSource:
    text = data["base"]
    if not isinstance(text, str):
        raise CatalogError(f"{key}: base must be a hole id, got {text!r}")
    base_id = HoleId.parse(text)
    if str(base_id) != text:
        raise CatalogError(
            f"{key}: base {text!r} is not canonical; write it as {base_id}"
        )
    base = bases.get(base_id)
    if base is None:
        raise CatalogError(
            f"{key}: base {base_id} is not a vanilla hole in the catalog; a derived "
            "hole's base is a vanilla hole"
        )
    return DerivedSource(base, check_index_path(key, data["delta"], "delta"), root)


@dataclass(frozen=True)
class CommunityCourse:
    """A community course: its display name and the author its holes are credited to
    unless a hole names its own. Its holes are the lineages `<slug>/01`-`<slug>/18`."""

    name: str
    author: str

    def to_json(self) -> dict:
        return {"name": self.name, "author": self.author}


def course_lineage(course: str, hole: int) -> str:
    """`georgia_pines/07`, as a vanilla course's are."""
    return f"{course}/{hole:02d}"


def _course_from_json(slug: str, data: object) -> CommunityCourse:
    if not OWNER_PATTERN.fullmatch(slug):
        raise CatalogError(f"course {slug!r} must match {OWNER_PATTERN.pattern}")
    if slug in VANILLA_OWNERS or slug == COMMUNITY:
        raise CatalogError(f"course {slug!r} is an owner no community course may take")
    if not (isinstance(data, dict) and set(data) == {"name", "author"}):
        raise CatalogError(f"course {slug}: needs exactly 'name' and 'author'")
    for key in ("name", "author"):
        if not (isinstance(data[key], str) and data[key].strip()):
            raise CatalogError(f"course {slug}: {key} must be a non-empty string")
    return CommunityCourse(data["name"], data["author"])


_COURSE_SLUG = re.compile(r"(0[1-9]|1[0-8])")


def _check_course_holes(
    courses: Mapping[str, CommunityCourse], entries: Mapping[HoleId, CatalogEntry]
) -> None:
    """A listed course's owner holds only its own community holes, 01-18."""
    for hole_id, entry in entries.items():
        owner, slug = hole_id.lineage.split("/")
        if owner not in courses:
            continue
        if entry.kind != COMMUNITY or not _COURSE_SLUG.fullmatch(slug):
            raise CatalogError(
                f"{hole_id}: {owner} is a community course, which holds only its own "
                "holes, 01-18"
            )


@dataclass(frozen=True)
class Catalog:
    """The frozen index. `version` increases whenever entries are added or withdrawn, or
    a course is listed."""

    version: int
    entries: Mapping[HoleId, CatalogEntry] = field(default_factory=dict)
    #: community courses by slug, the owner of their holes' lineages
    courses: Mapping[str, CommunityCourse] = field(default_factory=dict)

    def __post_init__(self):
        _check_course_holes(self.courses, self.entries)

    @classmethod
    def load(cls, path: Path = DEFAULT_INDEX) -> "Catalog":
        path = Path(path)
        return cls.from_json(json.loads(path.read_text()), root=path.parent)

    @classmethod
    def from_json(cls, data: dict, root: Path = DEFAULT_INDEX.parent) -> "Catalog":
        """The index. `root` is the directory its deltas and community holes are under."""
        if not {"version", "holes"} <= set(data) <= {"version", "holes", "courses"}:
            raise CatalogError(
                "catalog index needs 'version' and 'holes', and may have 'courses'; "
                f"got {sorted(data)}"
            )
        courses = {
            slug: _course_from_json(slug, value)
            for slug, value in data.get("courses", {}).items()
        }
        entries: dict[HoleId, CatalogEntry] = {}
        derived = {}
        for key, value in data["holes"].items():
            if _is_derived(value):
                derived[key] = value
                continue
            entry = _entry_from_json(key, value, {}, root)
            entries[entry.id] = entry
        vanilla = {
            hole_id: entry
            for hole_id, entry in entries.items()
            if entry.kind == VANILLA
        }
        for key, value in derived.items():
            entry = _entry_from_json(key, value, vanilla, root)
            entries[entry.id] = entry
        return cls(data["version"], entries, courses)

    def to_json(self) -> dict:
        data: dict = {"version": self.version}
        if self.courses:
            data["courses"] = {
                slug: self.courses[slug].to_json() for slug in sorted(self.courses)
            }
        data["holes"] = {
            str(hole_id): self.entries[hole_id].to_json()
            for hole_id in sorted(self.entries)
        }
        return data

    def save(self, path: Path = DEFAULT_INDEX) -> None:
        Path(path).write_text(json.dumps(self.to_json(), indent=2) + "\n")

    def __getitem__(self, hole_id: HoleId | str) -> CatalogEntry:
        parsed = HoleId.parse(hole_id)
        try:
            return self.entries[parsed]
        except KeyError:
            raise CatalogError(f"{parsed} is not in the catalog") from None

    def __contains__(self, hole_id: HoleId | str) -> bool:
        return HoleId.parse(hole_id) in self.entries

    def __iter__(self) -> Iterator[CatalogEntry]:
        return iter(self.entries[hole_id] for hole_id in sorted(self.entries))

    def __len__(self) -> int:
        return len(self.entries)

    def author_for(self, lineage: str, hole_author: str | None) -> str | None:
        """Who a hole published under `lineage` is credited to: the hole's own author,
        or its course's when it is a course's hole and names none."""
        if hole_author:
            return hole_author
        course = self.courses.get(lineage.split("/")[0])
        return course.author if course else None

    def lineages(self) -> set[str]:
        return {hole_id.lineage for hole_id in self.entries}

    def newest(self) -> dict[str, CatalogEntry]:
        """Each lineage's highest version, the only one generation may draw.

        Supersession never rolls back: a lineage whose highest version is withdrawn has no
        entry here, even when an older version is not withdrawn. Nor has a derived hole
        whose base is withdrawn, since it cannot be built without it.
        """
        highest: dict[str, CatalogEntry] = {}
        for entry in self:
            highest[entry.id.lineage] = entry  # iteration is sorted, so versions ascend
        return {lineage: entry for lineage, entry in highest.items() if entry.live}

    def course_of(self, entry: CatalogEntry) -> str | None:
        """The course a hole is from, as its lineages name it: a vanilla hole's
        (`jp_uk`), a derived hole's base's, or a listed community course's
        (`georgia_pines`). None for a loose community hole."""
        if isinstance(entry.source, DerivedSource):
            entry = entry.source.base
        owner = entry.id.lineage.split("/")[0]
        if entry.kind == VANILLA or owner in self.courses:
            return owner
        return None

    def course_hole(self, entry: CatalogEntry) -> int | None:
        """The hole's number on the course `course_of` names, None with no course."""
        if isinstance(entry.source, DerivedSource):
            entry = entry.source.base
        if isinstance(entry.source, RomSource):
            return entry.source.hole
        if self.course_of(entry) is None:
            return None
        return int(entry.id.lineage.split("/")[1])


class HoleStore:
    """Resolves catalog entries to hole data under a root directory, verifying each hash.

    Vanilla holes live where the dump tools write them: `<root>/<course>/hole_NN.json` for
    the US ROM and `<root>/jp/<course>/hole_NN.json` for Mario Open. Neither a community
    hole nor a derived hole has a file here: a community hole is its frozen file beside the
    index, and a derived hole is its base, from this store, with its delta applied, worked
    out on each load.
    """

    def __init__(self, root: Path = DEFAULT_COURSES):
        self.root = Path(root)

    def path_for(self, entry: CatalogEntry) -> Path:
        """The file an entry's own data is in: its hole file, or a derived hole's delta."""
        source = entry.source
        if isinstance(source, DerivedSource | FileSource):
            return source.path
        if source.rom == US_ROM:
            return self.root / source.course / f"hole_{source.hole:02d}.json"
        if source.rom == JP_ROM:
            return self.root / "jp" / source.course / f"hole_{source.hole:02d}.json"
        raise CatalogError(f"{entry.id}: unknown source ROM {source.rom!r}")

    def has(self, entry: CatalogEntry) -> bool:
        """Whether the entry's data is here to load: its file, and for a derived hole
        its base's too. A checkout without a ROM's dump has neither that ROM's holes nor
        the holes derived from them."""
        source = entry.source
        if isinstance(source, DerivedSource) and not self.has(source.base):
            return False
        return self.path_for(entry).exists()

    def load(self, entry: CatalogEntry, *, even_withdrawn: bool = False) -> HoleData:
        """The entry's hole, checked against its hash.

        A withdrawn entry is refused unless `even_withdrawn`, which is for showing a hole
        a seed already holds, never for building with it.
        """
        if entry.withdrawn and not even_withdrawn:
            raise CatalogError(f"{entry.id} is withdrawn")
        path = self.path_for(entry)
        if not path.exists():
            raise CatalogError(f"{entry.id}: hole data not found at {path}")
        if isinstance(entry.source, DerivedSource):
            hole = self._derive(entry.id, entry.source, even_withdrawn)
        else:
            hole = HoleData()
            hole.load(str(path))
        actual = content_hash(hole)
        if actual != entry.content_hash:
            raise CatalogError(
                f"{entry.id}: {path} has content hash {actual}, catalog has {entry.content_hash}"
            )
        return hole

    def _derive(
        self, hole_id: HoleId, source: DerivedSource, even_withdrawn: bool
    ) -> HoleData:
        try:
            base = self.load(source.base, even_withdrawn=even_withdrawn)
        except CatalogError as problem:
            raise CatalogError(f"{hole_id}: its base, {problem}") from None
        try:
            delta = json.loads(source.path.read_text())
            derived = hole_delta.apply(canonical_dict(base), delta, str(source.base.id))
        except (ValueError, KeyError, TypeError) as problem:
            raise CatalogError(f"{hole_id}: {source.path}: {problem}") from None
        return HoleData.from_dict(derived)


# -- Syncing vanilla holes -----------------------------------------------------------------

VANILLA_COURSES: tuple[tuple[str, str, int], ...] = (
    *(
        (US_ROM, course["name"], rom_utils.HOLES_PER_COURSE)
        for course in rom_utils.COURSES
    ),
    *(
        (JP_ROM, course["name"], jp_rom_utils.HOLES_PER_COURSE)
        for course in jp_rom_utils.COURSES
    ),
)


def vanilla_lineage(rom: str, course: str, hole: int) -> str:
    """`nes_us/07` for the US ROM's courses; Mario Open's dump names already carry `jp_`."""
    prefix = f"nes_{course}" if rom == US_ROM else course
    return f"{prefix}/{hole:02d}"


#: the lineage owners that name a vanilla course, which no other hole may take
VANILLA_OWNERS = frozenset(
    vanilla_lineage(rom, course, 1).split("/")[0] for rom, course, _ in VANILLA_COURSES
)


def vanilla_entry(
    store: HoleStore, rom: str, course: str, hole_number: int
) -> CatalogEntry | None:
    """The version 1 entry for a vanilla hole as dumped under the store, or None if absent."""
    source = RomSource(rom, course, hole_number)
    hole_id = HoleId(vanilla_lineage(rom, course, hole_number))
    probe = CatalogEntry(hole_id, source, "", 0, 0, VANILLA_AUTHOR)
    path = store.path_for(probe)
    if not path.exists():
        return None
    hole = HoleData()
    hole.load(str(path))
    return replace(
        probe,
        content_hash=content_hash(hole),
        par=hole.metadata["par"],
        distance=hole.metadata["distance"],
    )


@dataclass
class SyncReport:
    catalog: Catalog
    added: list[HoleId] = field(default_factory=list)
    verified: list[HoleId] = field(default_factory=list)
    absent: list[HoleId] = field(default_factory=list)
    mismatched: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.mismatched


def sync_vanilla(catalog: Catalog, store: HoleStore) -> SyncReport:
    """Add version 1 entries for dumped vanilla holes the catalog lacks; verify the rest.

    Never removes or rewrites an entry. An existing entry whose data no longer matches is
    reported in `mismatched`: changed data needs a new version, added by hand.
    """
    entries = dict(catalog.entries)
    report = SyncReport(catalog)
    for rom, course, hole_count in VANILLA_COURSES:
        for number in range(1, hole_count + 1):
            computed = vanilla_entry(store, rom, course, number)
            hole_id = HoleId(vanilla_lineage(rom, course, number))
            existing = entries.get(hole_id)
            if computed is None:
                if existing is not None:
                    report.absent.append(hole_id)
                continue
            if existing is None:
                entries[hole_id] = computed
                report.added.append(hole_id)
            elif existing.withdrawn:
                continue
            elif existing != computed:
                fields = [
                    name
                    for name in ("source", "content_hash", "par", "distance", "author")
                    if getattr(existing, name) != getattr(computed, name)
                ]
                report.mismatched.append(
                    f"{hole_id}: {', '.join(fields)} differ from {store.path_for(existing)}; "
                    "catalog entries never change, so changed data needs a new version"
                )
            else:
                report.verified.append(hole_id)
    if report.added:
        report.catalog = Catalog(catalog.version + 1, entries, catalog.courses)
    return report
