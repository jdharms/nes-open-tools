#!/usr/bin/env python3
"""Print and record the hashes of the randomizer website's versioned pages.

A page whose frontmatter gives a `version` shows that version and the SHA-256 of its
Markdown body, and the site refuses to start unless server/content/pages/versions.toml
records that hash under that version (ADR 0043). After changing a versioned page's text,
give it a new version and record it.

  show      every versioned page's version, its hash, and whether it is recorded
  record    record a page's hash under its current version; refuses to change a
            version already recorded with another hash
"""

import argparse
import sys
from pathlib import Path

from server.pages import (
    PAGES_DIR,
    VERSIONS_NAME,
    PageError,
    load_versions,
    page_version,
    save_versions,
)

EXAMPLES = """
examples:
  golf-site-page-version show
  golf-site-page-version record contribution-policy
"""


def cmd_show(args: argparse.Namespace) -> int:
    recorded = load_versions(args.pages / VERSIONS_NAME)
    for path in sorted(args.pages.glob("*.md")):
        version, digest = page_version(path)
        if version is None:
            continue
        known = recorded.get(path.stem, {}).get(version)
        state = (
            "recorded"
            if known == digest
            else "not recorded"
            if known is None
            else "CHANGED since recorded"
        )
        print(f"{path.stem}  {version}  {digest}  {state}")
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    path = args.pages / f"{args.slug}.md"
    if not path.is_file():
        raise PageError(f"no page {path}")
    version, digest = page_version(path)
    if version is None:
        raise PageError(f"{args.slug} is not versioned; give it a version first")
    versions_path = args.pages / VERSIONS_NAME
    recorded = load_versions(versions_path)
    table = recorded.setdefault(args.slug, {})
    if table.get(version) == digest:
        print(f"{args.slug} {version} is recorded already: {digest}")
        return 0
    if version in table:
        raise PageError(
            f"{args.slug} {version} is recorded with another hash, {table[version]}; "
            "the text has changed, so give it a new version"
        )
    for other, known in table.items():
        if known == digest:
            raise PageError(f"{args.slug} {version} has the same text as {other}")
    table[version] = digest
    save_versions(versions_path, recorded)
    print(f"recorded {args.slug} {version}: {digest}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").strip().splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXAMPLES,
    )
    parser.add_argument(
        "--pages", type=Path, default=PAGES_DIR, help="the pages directory"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show", help="every versioned page and its hash")
    show.set_defaults(func=cmd_show)
    record = commands.add_parser(
        "record", help="record a page's hash under its current version"
    )
    record.add_argument("slug", help="the page, e.g. contribution-policy")
    record.set_defaults(func=cmd_record)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return args.func(args)
    except (PageError, OSError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
