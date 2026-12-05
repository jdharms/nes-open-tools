"""Loading, validating, and rendering the site's checked-in Markdown pages."""

import hashlib
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from markupsafe import Markup

from server.pages import (
    VERSIONS_NAME,
    PageCatalog,
    PageError,
    load_versions,
    page_version,
    save_versions,
)

ROOT = Path(__file__).resolve().parents[2]


def write_page(
    directory: Path, name: str, frontmatter: str, body: str = "Body."
) -> None:
    (directory / name).write_text(f"+++\n{frontmatter}\n+++\n\n{body}\n")


def test_an_empty_directory_is_an_empty_catalog(tmp_path):
    catalog = PageCatalog.load(tmp_path)
    assert catalog.pages == ()
    assert catalog.listed == ()


def test_a_page_uses_its_filename_and_metadata_defaults(tmp_path):
    write_page(tmp_path, "playing-guide.md", 'title = "  Playing Guide  "')
    page = PageCatalog.load(tmp_path).pages[0]
    assert page.slug == "playing-guide"
    assert page.title == "Playing Guide"
    assert page.nav_title == "Playing Guide"
    assert page.order == 100
    assert page.enabled
    assert page.listed
    assert isinstance(page.body_html, Markup)
    assert page.body_html == "<p>Body.</p>\n"


def test_explicit_metadata_and_markdown_features(tmp_path):
    write_page(
        tmp_path,
        "reference.md",
        "\n".join(
            [
                'title = "Reference"',
                'nav_title = "Short"',
                "order = 12",
                "enabled = true",
                "listed = false",
            ]
        ),
        "## Section\n\n| A | B |\n| - | - |\n| 1 | 2 |",
    )
    page = PageCatalog.load(tmp_path).pages[0]
    assert (page.nav_title, page.order, page.enabled, page.listed) == (
        "Short",
        12,
        True,
        False,
    )
    assert "<h2>Section</h2>" in page.body_html
    assert "<table>" in page.body_html


def test_raw_html_is_not_rendered(tmp_path):
    write_page(tmp_path, "safe.md", 'title = "Safe"', '<script>alert("x")</script>')
    html = PageCatalog.load(tmp_path).pages[0].body_html
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_listed_pages_are_enabled_and_sorted_for_display(tmp_path):
    write_page(tmp_path, "zulu.md", 'title = "Zulu"\norder = 1')
    write_page(tmp_path, "alpha.md", 'title = "Alpha"\norder = 1')
    write_page(tmp_path, "later.md", 'title = "Later"\norder = 2')
    write_page(tmp_path, "unlisted.md", 'title = "Unlisted"\nlisted = false')
    write_page(
        tmp_path, "disabled.md", 'title = "Disabled"\nenabled = false\nlisted = false'
    )
    catalog = PageCatalog.load(tmp_path)
    assert [page.slug for page in catalog.listed] == ["alpha", "zulu", "later"]
    unlisted = catalog.get("unlisted")
    assert unlisted is not None
    assert unlisted.slug == "unlisted"
    assert catalog.get("disabled") is None
    assert catalog.get("missing") is None


@pytest.mark.parametrize(
    ("name", "source", "problem"),
    [
        ("bad.md", "Body only", "first line"),
        ("bad.md", '+++\ntitle = "Bad"\n', "missing closing"),
        ("bad.md", "+++\ntitle = [\n+++\n", "invalid TOML"),
        ("bad.md", "+++\norder = 1\n+++\n", "title must be a nonempty string"),
        ("bad.md", '+++\ntitle = " "\n+++\n', "title must be a nonempty string"),
        ("bad.md", '+++\ntitle = "Bad"\nunknown = 1\n+++\n', "unknown frontmatter"),
        (
            "bad.md",
            '+++\ntitle = "Bad"\nnav_title = 1\n+++\n',
            "nav_title must be a nonempty string",
        ),
        (
            "bad.md",
            '+++\ntitle = "Bad"\norder = true\n+++\n',
            "order must be an integer",
        ),
        (
            "bad.md",
            '+++\ntitle = "Bad"\nenabled = 1\n+++\n',
            "enabled must be a boolean",
        ),
        ("bad.md", '+++\ntitle = "Bad"\nlisted = 1\n+++\n', "listed must be a boolean"),
        (
            "bad.md",
            '+++\ntitle = "Bad"\nenabled = false\nlisted = true\n+++\n',
            "disabled page cannot be listed",
        ),
    ],
)
def test_malformed_pages_name_the_file(tmp_path, name, source, problem):
    (tmp_path / name).write_text(source)
    with pytest.raises(PageError, match=problem) as caught:
        PageCatalog.load(tmp_path)
    assert name in str(caught.value)


def test_invalid_filename_is_rejected(tmp_path):
    write_page(tmp_path, "Bad_Name.md", 'title = "Bad"')
    with pytest.raises(PageError, match="Bad_Name.md.*filename"):
        PageCatalog.load(tmp_path)


def write_collection(directory: Path, name: str = "updates", intro: str = "") -> Path:
    collection = directory / name
    collection.mkdir()
    write_page(collection, "_index.md", 'title = "Updates"', intro)
    return collection


def test_a_directory_is_a_collection_with_its_index_metadata(tmp_path):
    collection = write_collection(tmp_path, intro="An *intro*.")
    write_page(collection, "first.md", 'title = "First"\ndate = 2026-10-01', "Hi.")
    page = PageCatalog.load(tmp_path).pages[0]
    assert page.slug == "updates"
    assert page.title == "Updates"
    assert page.collection
    assert page.body_html == "<p>An <em>intro</em>.</p>\n"
    [entry] = page.entries
    assert entry.slug == "first"
    assert entry.title == "First"
    assert entry.date == date(2026, 10, 1)
    assert isinstance(entry.body_html, Markup)
    assert entry.body_html == "<p>Hi.</p>\n"


def test_an_entry_summary_is_stripped_and_an_empty_one_is_none(tmp_path):
    collection = write_collection(tmp_path)
    write_page(
        collection, "a.md", 'title = "A"\ndate = 2026-01-03\nsummary = " New modes "'
    )
    write_page(collection, "b.md", 'title = "B"\ndate = 2026-01-02\nsummary = ""')
    write_page(collection, "c.md", 'title = "C"\ndate = 2026-01-01')
    page = PageCatalog.load(tmp_path).pages[0]
    assert [entry.summary for entry in page.entries] == ["New modes", None, None]


def test_newest_is_a_collection_s_first_entry(tmp_path):
    collection = write_collection(tmp_path)
    write_page(collection, "old.md", 'title = "Old"\ndate = 2026-01-01')
    write_page(collection, "new.md", 'title = "New"\ndate = 2026-02-01')
    write_page(tmp_path, "plain.md", 'title = "Plain"')
    catalog = PageCatalog.load(tmp_path)
    updates = catalog.get("updates")
    plain = catalog.get("plain")
    assert updates is not None and plain is not None
    assert updates.newest is not None and updates.newest.slug == "new"
    assert plain.newest is None


def test_a_page_file_is_not_a_collection(tmp_path):
    write_page(tmp_path, "plain.md", 'title = "Plain"')
    page = PageCatalog.load(tmp_path).pages[0]
    assert not page.collection
    assert page.entries == ()


def test_a_collection_with_only_its_index_has_no_entries(tmp_path):
    write_collection(tmp_path)
    page = PageCatalog.load(tmp_path).pages[0]
    assert page.collection
    assert page.entries == ()


def test_entries_are_newest_first_with_ties_broken_by_filename(tmp_path):
    collection = write_collection(tmp_path)
    write_page(collection, "v1-0-0.md", 'title = "A"\ndate = 2026-01-01')
    write_page(collection, "v3-0-0.md", 'title = "B"\ndate = 2026-10-01')
    write_page(collection, "v3-0-1.md", 'title = "C"\ndate = 2026-10-01')
    write_page(collection, "v2-0-0.md", 'title = "D"\ndate = 2026-05-01')
    page = PageCatalog.load(tmp_path).pages[0]
    assert [entry.slug for entry in page.entries] == [
        "v3-0-1",
        "v3-0-0",
        "v2-0-0",
        "v1-0-0",
    ]


def test_disabled_entries_are_dropped(tmp_path):
    collection = write_collection(tmp_path)
    write_page(collection, "shown.md", 'title = "Shown"\ndate = 2026-01-01')
    write_page(
        collection,
        "draft.md",
        'title = "Draft"\ndate = 2026-02-01\nenabled = false',
    )
    page = PageCatalog.load(tmp_path).pages[0]
    assert [entry.slug for entry in page.entries] == ["shown"]


def test_a_disabled_entry_is_still_validated(tmp_path):
    collection = write_collection(tmp_path)
    write_page(collection, "draft.md", 'title = "Draft"\nenabled = false')
    with pytest.raises(PageError, match="updates/draft.md: date"):
        PageCatalog.load(tmp_path)


def test_raw_html_is_not_rendered_in_entries(tmp_path):
    collection = write_collection(tmp_path)
    write_page(
        collection,
        "entry.md",
        'title = "Entry"\ndate = 2026-01-01',
        "<script>alert(1)</script>",
    )
    html = PageCatalog.load(tmp_path).pages[0].entries[0].body_html
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_collection_index_metadata_is_validated_like_a_page(tmp_path):
    collection = tmp_path / "updates"
    collection.mkdir()
    write_page(collection, "_index.md", 'title = "Updates"\norder = "1"')
    with pytest.raises(PageError, match="updates/_index.md: order must be an integer"):
        PageCatalog.load(tmp_path)


def test_non_markdown_files_in_a_collection_are_ignored(tmp_path):
    collection = write_collection(tmp_path)
    (collection / "notes.txt").write_text("not an entry")
    assert PageCatalog.load(tmp_path).pages[0].entries == ()


@pytest.mark.parametrize(
    ("name", "source", "problem"),
    [
        ("entry.md", "date = 2026-01-01", "title must be a nonempty string"),
        ("entry.md", 'title = "Entry"', "date must be a TOML date"),
        (
            "entry.md",
            'title = "Entry"\ndate = "2026-01-01"',
            "date must be a TOML date",
        ),
        (
            "entry.md",
            'title = "Entry"\ndate = 2026-01-01T12:00:00',
            "date must be a TOML date",
        ),
        (
            "entry.md",
            'title = "Entry"\ndate = 2026-01-01\nenabled = 1',
            "enabled must be a boolean",
        ),
        (
            "entry.md",
            'title = "Entry"\ndate = 2026-01-01\nsummary = 1',
            "summary must be a string",
        ),
        (
            "entry.md",
            'title = "Entry"\ndate = 2026-01-01\norder = 1',
            "unknown frontmatter",
        ),
        ("Bad_Entry.md", 'title = "Entry"\ndate = 2026-01-01', "filename"),
        ("_draft.md", 'title = "Entry"\ndate = 2026-01-01', "filename"),
    ],
)
def test_malformed_entries_name_the_file(tmp_path, name, source, problem):
    collection = write_collection(tmp_path)
    write_page(collection, name, source)
    with pytest.raises(PageError, match=problem) as caught:
        PageCatalog.load(tmp_path)
    assert f"updates/{name}" in str(caught.value)


def test_a_collection_needs_an_index(tmp_path):
    collection = tmp_path / "updates"
    collection.mkdir()
    write_page(collection, "entry.md", 'title = "Entry"\ndate = 2026-01-01')
    with pytest.raises(PageError, match="updates: a collection needs _index.md"):
        PageCatalog.load(tmp_path)


def test_an_invalid_collection_directory_name_is_rejected(tmp_path):
    write_collection(tmp_path, "Bad_Name")
    with pytest.raises(PageError, match="Bad_Name: directory name"):
        PageCatalog.load(tmp_path)


def test_directories_inside_a_collection_are_rejected(tmp_path):
    collection = write_collection(tmp_path)
    (collection / "nested").mkdir()
    with pytest.raises(PageError, match="updates/nested: collections cannot contain"):
        PageCatalog.load(tmp_path)


def test_a_page_file_and_collection_cannot_share_a_slug(tmp_path):
    write_collection(tmp_path)
    write_page(tmp_path, "updates.md", 'title = "Updates"')
    with pytest.raises(PageError, match=r"named \['updates'\]"):
        PageCatalog.load(tmp_path)


def test_a_disabled_collection_is_absent(tmp_path):
    collection = tmp_path / "updates"
    collection.mkdir()
    write_page(
        collection, "_index.md", 'title = "Updates"\nenabled = false\nlisted = false'
    )
    catalog = PageCatalog.load(tmp_path)
    assert catalog.get("updates") is None
    assert catalog.listed == ()


def test_the_checked_in_pages_load():
    PageCatalog.load()


def test_missing_directory_is_rejected(tmp_path):
    missing = tmp_path / "missing"
    with pytest.raises(PageError, match="directory does not exist"):
        PageCatalog.load(missing)


# -- Versioned pages (ADR 0040) -------------------------------------------------------


def record(directory: Path, slug: str, versions: dict[str, str]) -> None:
    save_versions(directory / VERSIONS_NAME, {slug: versions})


def test_a_versioned_page_carries_its_version_and_the_hash_of_its_body(tmp_path):
    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.0"', "Terms.")
    digest = hashlib.sha256(b"\nTerms.\n").hexdigest()
    record(tmp_path, "policy", {"1.0": digest})
    page = PageCatalog.load(tmp_path).pages[0]
    assert (page.version, page.content_hash) == ("1.0", digest)


def test_the_hash_ignores_frontmatter_and_line_endings(tmp_path):
    path = tmp_path / "policy.md"
    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.0"', "Terms.")
    first = page_version(path)
    path.write_bytes(
        b'+++\r\ntitle = "New"\r\norder = 5\r\nversion = "1.0"\r\n+++\r\n\r\nTerms.\r\n'
    )
    assert page_version(path) == first


def test_an_unversioned_page_has_no_hash(tmp_path):
    write_page(tmp_path, "page.md", 'title = "Page"')
    page = PageCatalog.load(tmp_path).pages[0]
    assert (page.version, page.content_hash) == (None, None)


def test_a_versioned_page_must_be_recorded(tmp_path):
    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.0"')
    with pytest.raises(PageError, match="version 1.0 is not recorded"):
        PageCatalog.load(tmp_path)


def test_text_changed_without_a_new_version_is_refused(tmp_path):
    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.0"', "Terms.")
    record(tmp_path, "policy", {"1.0": page_version(tmp_path / "policy.md")[1]})
    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.0"', "Other.")
    with pytest.raises(PageError, match="has changed since version 1.0"):
        PageCatalog.load(tmp_path)


@pytest.mark.parametrize(
    "frontmatter, problem",
    [
        ('title = "P"\nversion = 1.0', "version must be a string"),
        ('title = "P"\nversion = "v1"', "version must be a string"),
    ],
)
def test_a_malformed_version_is_refused(tmp_path, frontmatter, problem):
    write_page(tmp_path, "policy.md", frontmatter)
    with pytest.raises(PageError, match=problem):
        PageCatalog.load(tmp_path)


def test_a_collection_cannot_be_versioned(tmp_path):
    (tmp_path / "updates").mkdir()
    write_page(tmp_path / "updates", "_index.md", 'title = "U"\nversion = "1.0"')
    with pytest.raises(PageError, match="cannot be versioned"):
        PageCatalog.load(tmp_path)


@pytest.mark.parametrize(
    "text, problem",
    [
        ('[p]\n"1.0" = "abc"\n', "needs a SHA-256"),
        (f'[p]\n"one" = "{"0" * 64}"\n', "malformed"),
        (f'[p]\n"1.0" = "{"0" * 64}"\n"1.1" = "{"0" * 64}"\n', "two versions"),
        ('p = "x"\n', "must be a table"),
    ],
)
def test_a_malformed_versions_file_is_refused(tmp_path, text, problem):
    (tmp_path / VERSIONS_NAME).write_text(text)
    with pytest.raises(PageError, match=problem):
        PageCatalog.load(tmp_path)


def test_the_versions_file_round_trips_in_recorded_order(tmp_path):
    versions = {"b": {"2.0": "1" * 64, "1.0": "2" * 64}, "a": {"1.0": "3" * 64}}
    save_versions(tmp_path / VERSIONS_NAME, versions)
    loaded = load_versions(tmp_path / VERSIONS_NAME)
    assert loaded == versions and list(loaded["b"]) == ["2.0", "1.0"]


def test_the_checked_in_pages_load_with_their_versions_recorded():
    PageCatalog.load()


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "tools.page_version", *map(str, args)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_the_cli_records_a_version_and_refuses_to_rewrite_it(tmp_path):
    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.0"', "Terms.")
    shown = run_cli("--pages", tmp_path, "show")
    assert "policy  1.0" in shown.stdout and "not recorded" in shown.stdout
    assert run_cli("--pages", tmp_path, "record", "policy").returncode == 0
    assert PageCatalog.load(tmp_path).pages[0].version == "1.0"
    assert "recorded already" in run_cli("--pages", tmp_path, "record", "policy").stdout

    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.0"', "Other.")
    refused = run_cli("--pages", tmp_path, "record", "policy")
    assert refused.returncode == 1 and "give it a new version" in refused.stderr
    assert "CHANGED" in run_cli("--pages", tmp_path, "show").stdout

    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.1"', "Other.")
    assert run_cli("--pages", tmp_path, "record", "policy").returncode == 0
    assert list(load_versions(tmp_path / VERSIONS_NAME)["policy"]) == ["1.0", "1.1"]

    write_page(tmp_path, "policy.md", 'title = "Policy"\nversion = "1.2"', "Other.")
    same = run_cli("--pages", tmp_path, "record", "policy")
    assert same.returncode == 1 and "same text as 1.1" in same.stderr


def test_the_hash_is_of_the_body_s_exact_bytes_even_without_a_final_newline(tmp_path):
    # ADR 0043 gives `sed '1,/^+++$/d' <page>.md | sha256sum` to check it by hand
    path = tmp_path / "policy.md"
    path.write_bytes(b'+++\ntitle = "P"\nversion = "1.0"\n+++\n\nTerms.\nLast line.')
    assert page_version(path)[1] == hashlib.sha256(b"\nTerms.\nLast line.").hexdigest()
