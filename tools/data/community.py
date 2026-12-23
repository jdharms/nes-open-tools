#!/usr/bin/env python3
"""
NES Open Tournament Golf - Community hole publisher

A community hole is a contributor's own hole. Its working copy lives under
courses/community/ and stays theirs to edit; publishing puts a frozen copy beside the
catalog index and an entry naming it, and a changed working copy published again is the
next version (docs/community_holes.md, ADR 0027). Every credit is an author slug from
the registry, data/catalog/authors.json (ADR 0041).

  hole      publish one hole under its author, <author>/<slug>
  course    publish a community course's folder of 18 holes as <course>/01-18; either
            may leave what it publishes out of the default pool and tag it, writing
            curation in the same step (ADR 0052)
  withdraw  withdraw every version of a community hole, at its author's request or
            for an editorial reason (ADR 0045)
  new       list, add or roll off the new holes: the community holes tagged new, which
            the new_min rule counts, with the date each was added (ADR 0042)
  check     every community hole loads to its hash, takes every transform, credits a
            registered author and, if loose, has a display name; the new tags and the
            new holes list agree. It lists the holes out of the default pool
"""

import argparse
import datetime
import sys
from collections import Counter
from pathlib import Path

from golf.formats.hole_data import HoleData
from golf.randomizer.authors import DEFAULT_AUTHORS, Authors
from golf.randomizer.catalog import DEFAULT_INDEX, Catalog, CatalogError
from golf.randomizer.community import (
    Publication,
    check_community,
    community_entries,
    curate_published,
    load_course_folder,
    publish_course,
    publish_hole,
    withdraw_lineage,
)
from golf.randomizer.curation import DEFAULT_CURATION, CurationSnapshot
from golf.randomizer.new_holes import (
    DEFAULT_NEW_HOLES,
    NewHoles,
    check_new_holes,
    mark_new,
    unmark_new,
)

EXAMPLES = """
examples:
  golf-community hole courses/community/pinesfan/island_green.json pinesfan/island_green --dry-run
  golf-community course courses/community/georgia_pines georgia_pines --name "Georgia Pines" --author pinesfan --dry-run
  golf-community course courses/community/georgia_pines georgia_pines
  golf-community course courses/community/pitch_and_putt pitch_and_putt --name "Pitch and Putt" --author c0007 --out-of-default-pool --tag pitch_and_putt --dry-run
  golf-community withdraw pinesfan/island_green --dry-run
  golf-community new list
  golf-community new add pinesfan/island_green pinesfan/long_carry --dry-run
  golf-community new remove pinesfan/old_favorite
  golf-community check
"""


def describe(publication: Publication) -> None:
    for entry in publication.entries:
        print(f"{entry.id}  par {entry.par}, {entry.distance} yards, by {entry.author}")
    if publication.unchanged:
        print(
            f"unchanged: {', '.join(str(hole_id) for hole_id in publication.unchanged)}"
        )
    for note in publication.notes:
        print(f"  note     {note}")


def finish(publication: Publication, args: argparse.Namespace) -> int:
    describe(publication)
    before = CurationSnapshot.load(args.curation)
    curation = curate_published(
        before,
        publication,
        out_of_default_pool=args.out_of_default_pool,
        tags=tuple(args.tag),
    )
    records = [curation.for_hole(lineage) for lineage in publication.lineages]
    out = [
        lineage
        for lineage, record in zip(publication.lineages, records, strict=True)
        if not record.default_pool
    ]
    if out:
        print(f"out of the default pool: {', '.join(out)}")
    if args.tag:
        print(f"tagged {', '.join(sorted(set(args.tag)))}: {len(records)} holes")
    paths = [str(publication.path_for(hole_id)) for hole_id in publication.files]
    curated = curation != before
    also = f" and {args.curation}" if curated else ""
    if args.dry_run:
        print(f"would write {len(paths)} hole files, {args.catalog}{also}")
        return 0
    publication.write(args.catalog)
    if curated:
        curation.save(args.curation)
    print(
        f"wrote {len(paths)} hole files, {args.catalog} (version "
        f"{publication.catalog.version}){also}"
    )
    return 0


def cmd_hole(args: argparse.Namespace) -> int:
    hole = HoleData()
    hole.load(args.hole)
    publication = publish_hole(
        Catalog.load(args.catalog),
        hole,
        args.lineage,
        root=args.catalog.parent,
        authors=Authors.load(args.authors),
    )
    return finish(publication, args)


def cmd_course(args: argparse.Namespace) -> int:
    publication = publish_course(
        Catalog.load(args.catalog),
        load_course_folder(args.folder),
        args.slug,
        root=args.catalog.parent,
        authors=Authors.load(args.authors),
        name=args.name,
        author=args.author,
    )
    return finish(publication, args)


def cmd_withdraw(args: argparse.Namespace) -> int:
    catalog = Catalog.load(args.catalog)
    withdrawn = withdraw_lineage(catalog, args.lineage)
    ids = [
        str(entry.id)
        for entry in withdrawn
        if entry.withdrawn and not catalog[entry.id].withdrawn
    ]
    print(f"withdrawn: {', '.join(ids)}")
    if args.dry_run:
        print(f"would write {args.catalog}")
        return 0
    withdrawn.save(args.catalog)
    print(f"wrote {args.catalog} (version {withdrawn.version})")
    return 0


def cmd_new_list(args: argparse.Namespace) -> int:
    catalog = Catalog.load(args.catalog)
    curation = CurationSnapshot.load(args.curation)
    new_holes = NewHoles.load(args.new_holes)
    newest = catalog.newest()
    pars: Counter[int] = Counter()
    for lineage in new_holes.oldest_first():
        entry = newest.get(lineage)
        par = f"par {entry.par}" if entry else "withdrawn"
        if entry:
            pars[entry.par] += 1
        name = curation.for_hole(lineage).display_name or "-"
        print(f"{new_holes.dates[lineage]}  {lineage:<32} {par:<9} {name}")
    counts = ", ".join(f"{pars[par]} par {par}" for par in sorted(pars)) or "none"
    print(f"{len(new_holes)} new holes, oldest first: {counts}")
    return 0


def change_new(args: argparse.Namespace, adding: bool) -> int:
    catalog = Catalog.load(args.catalog)
    curation = CurationSnapshot.load(args.curation)
    new_holes = NewHoles.load(args.new_holes)
    if adding:
        on = args.date or datetime.date.today()
        curation, new_holes = mark_new(catalog, curation, new_holes, args.lineages, on)
        print(f"new since {on}: {', '.join(args.lineages)}")
    else:
        curation, new_holes = unmark_new(curation, new_holes, args.lineages)
        print(f"rolled off: {', '.join(args.lineages)}")
    print(f"{len(new_holes)} new holes")
    if args.dry_run:
        print(f"would write {args.curation} and {args.new_holes}")
        return 0
    curation.save(args.curation)
    new_holes.save(args.new_holes)
    print(f"wrote {args.curation} and {args.new_holes}")
    return 0


def cmd_new_add(args: argparse.Namespace) -> int:
    return change_new(args, adding=True)


def cmd_new_remove(args: argparse.Namespace) -> int:
    return change_new(args, adding=False)


def cmd_check(args: argparse.Namespace) -> int:
    catalog = Catalog.load(args.catalog)
    curation = CurationSnapshot.load(args.curation)
    problems = check_community(catalog, Authors.load(args.authors), curation)
    problems += check_new_holes(catalog, curation, NewHoles.load(args.new_holes))
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    live = {entry.id.lineage for entry in community_entries(catalog) if entry.live}
    out = sorted(
        lineage for lineage in live if not curation.for_hole(lineage).default_pool
    )
    print(
        f"{len(community_entries(catalog))} community holes in "
        f"{len(catalog.courses)} courses and loose, no problems"
    )
    if out:
        print(f"{len(out)} out of the default pool: {', '.join(out)}")
    return 0


def add_curation_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--out-of-default-pool",
        action="store_true",
        help="leave every hole published out of the default pool, so a seed draws it "
        "only when its settings include it or a course mode plays its course (ADR "
        "0052); a later publish without it changes nothing",
    )
    command.add_argument(
        "--tag",
        action="append",
        default=[],
        help="a curation tag for every hole published, e.g. pitch_and_putt; repeatable",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").strip().splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXAMPLES,
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_INDEX,
        help="catalog index; community holes are kept under community/ beside it",
    )
    parser.add_argument(
        "--authors", type=Path, default=DEFAULT_AUTHORS, help="author registry"
    )
    parser.add_argument(
        "--curation",
        type=Path,
        default=DEFAULT_CURATION,
        help="curation file, which check reads loose holes' display names from, new "
        "adds and removes the new tag in, and publishing writes --out-of-default-pool "
        "and --tag to",
    )
    parser.add_argument(
        "--new-holes",
        type=Path,
        default=DEFAULT_NEW_HOLES,
        help="the dated list of new holes",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    hole = commands.add_parser("hole", help="publish one hole under its author")
    hole.add_argument("hole", type=Path, help="the hole file, which names its author")
    hole.add_argument(
        "lineage",
        help="<author>/<slug>, e.g. pinesfan/island_green; an existing one gets its "
        "next version",
    )
    hole.add_argument(
        "--dry-run", action="store_true", help="report without writing anything"
    )
    add_curation_options(hole)
    hole.set_defaults(func=cmd_hole)

    course = commands.add_parser("course", help="publish a community course's 18 holes")
    course.add_argument(
        "folder", type=Path, help="the course folder, with hole_01.json-hole_18.json"
    )
    course.add_argument("slug", help="the course's owner, e.g. georgia_pines")
    course.add_argument(
        "--name", help="its display name; needed the first time, corrects it later"
    )
    course.add_argument(
        "--author",
        help="the registered author its holes are credited to unless a hole names its "
        "own; needed the first time, corrects it later",
    )
    course.add_argument(
        "--dry-run", action="store_true", help="report without writing anything"
    )
    add_curation_options(course)
    course.set_defaults(func=cmd_course)

    withdraw = commands.add_parser(
        "withdraw", help="withdraw every version of a community hole"
    )
    withdraw.add_argument("lineage", help="<owner>/<slug>, e.g. pinesfan/island_green")
    withdraw.add_argument(
        "--dry-run", action="store_true", help="report without writing anything"
    )
    withdraw.set_defaults(func=cmd_withdraw)

    new = commands.add_parser(
        "new", help="list, add or roll off the new holes (ADR 0042)"
    )
    new_commands = new.add_subparsers(dest="new_command", required=True)
    new_list = new_commands.add_parser(
        "list", help="the new holes, oldest first, and how many of each par"
    )
    new_list.set_defaults(func=cmd_new_list)
    new_add = new_commands.add_parser(
        "add", help="tag community holes new and list them with today's date"
    )
    new_add.add_argument("lineages", nargs="+", help="<owner>/<slug> of each hole")
    new_add.add_argument(
        "--date",
        type=datetime.date.fromisoformat,
        help="the date to list them under, YYYY-MM-DD; today by default",
    )
    new_remove = new_commands.add_parser(
        "remove", help="roll holes off: clear their new tag and take them off the list"
    )
    new_remove.add_argument("lineages", nargs="+", help="<owner>/<slug> of each hole")
    for command, func in ((new_add, cmd_new_add), (new_remove, cmd_new_remove)):
        command.add_argument(
            "--dry-run", action="store_true", help="report without writing anything"
        )
        command.set_defaults(func=func)

    check = commands.add_parser(
        "check",
        help="every community hole loads to its hash and takes every transform; exit 1 "
        "otherwise",
    )
    check.set_defaults(func=cmd_check)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return args.func(args)
    except (CatalogError, OSError, ValueError, KeyError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
