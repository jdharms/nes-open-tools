# Community Holes

> **Note**: This document was written by Claude based on design and ideas by jdharms.

A community hole is a hole a contributor made, not one dumped from a ROM or derived from
one. It has two copies with different jobs (ADR 0027):

| Copy | Where | Changes |
|---|---|---|
| Working copy | `courses/community/` | Edited freely in the editor, and committed |
| Published copy | `data/catalog/community/`, beside the index | Never edited; a change is a new version |

The randomizer reads only the published copy, through its catalog entry
([catalog.md](catalog.md)). Editing a working copy changes no seed and breaks no entry
until it is published again.

Code: `golf/randomizer/community.py`, and the CLI `golf-community`
(`tools/data/community.py`).

## Courses and loose holes

**A course** is a folder of `hole_01.json`-`hole_18.json`, with the `golf-patch` recipe
that builds it, in `courses/community/<course>/`. Its holes publish as
`<course>/01`-`<course>/18`, as a vanilla course's are, and the index lists the course
with its display name and author. Georgia Pines is `courses/community/georgia_pines/`.

**A loose hole**, one sent on its own or with a few others, goes in
`courses/community/<author>/` and publishes under its author: `<author>/<slug>`.

An owner is either a listed course or an author. Publishing refuses a loose hole under a
course, a new course named like an existing author, and the vanilla owners.

## Credit

An author is a slug, listed with the name the site shows for them in the author
registry, `data/catalog/authors.json` (ADR 0041):

```json
{
  "authors": {
    "c0001": {"name": "concision"},
    "c0002": {"name": "Pines Fan"}
  }
}
```

Author slugs are numbers in the order authors are added, never a handle: the slug is
permanent in hole ids, seeds and paths, and a contributor may want to leave a username
behind, which the name alone carries. `c0000` is reserved, for Nintendo as the original
author, and a number is never reused.

The name is jdharms' to set and change; changing it changes no catalog entry or seed. A
hole file may name its `author`, by slug:

```json
{
  "hole": 7,
  "author": "<author slug>",
  "par": 4,
  ...
}
```

It never reaches the ROM, so it changes no content hash. A course's hole is credited to
its own `author`, or to the course's when it names none; a loose hole must name one.
Publishing refuses a credit the registry does not list, and copies the slug into the
catalog entry, which is what a seed stores. The site shows the registry's name for it at
render, or the stored text when the registry has none. A credit changed in a working copy
whose content is otherwise the same corrects the entry in place, with no new version.

The site pairs an author with the player's account, by hand, on the account's admin page
(`server/author_accounts.py`); `/admin/authors` lists the registry and each pairing.

## Consent

A contributor agrees to the site's contribution policy before their hole is published,
and jdharms keeps that record, outside the repository (ADR 0040). Nothing here checks
for it.

## Publishing

```bash
golf-community course courses/community/georgia_pines georgia_pines --name "Georgia Pines" --author <author> --dry-run
golf-community course courses/community/georgia_pines georgia_pines
golf-community hole courses/community/<author>/island_green.json <author>/island_green
golf-curate name <author>/island_green "Island Green"
golf-community withdraw <author>/island_green
golf-community check
```

Publishing a hole:

1. Drops the attribute rows the editor hid below the visible terrain, as `golf-derive`
   does; they would otherwise reach the ROM.
2. Refuses a hole no seed could be built with (`golf/formats/hole_check.py`, as
   `golf-derive` does) or that a transform cannot run on.
3. Skips a hole whose content matches its lineage's newest version, and refuses one
   identical to another lineage's live hole; a withdrawn hole's content may be published
   again (ADR 0045).
4. Otherwise makes the lineage's next version: `community/<owner>/<slug>.json`, or
   `<slug>@<version>.json` after the first, next to the index. A file there is never
   overwritten.
5. Writes the entries and bumps the index version.

`course` lists the course the first time, which needs `--name` and `--author`; later
they correct its listing in place. It republishes only the holes that changed. Curation
records (families, display names) are not written; `golf-curate` sets them. The one
exception is `--out-of-default-pool` and `--tag`, below, which write curation in the same
step as the index.

`check` loads every live community hole from where publishing put it, against its hash,
and runs the same checks again. It also reports a credit the registry does not list, and
a live loose hole with no curation display name, which the rangefinder lists it
by; `golf-curate name` sets one. `tests/unit/test_catalog.py` runs it on the checked-in
index.

## Start to finish

The `publish-community-holes` skill walks a session through these steps.

Publishing is permanent. Once committed, a hole's id, its file's path and a course's
listing never change ([catalog.md](catalog.md), guarantee 2). A mistake is mended with a
new version or a withdrawal, never by editing or removing what was published.

### A course

1. **Register the author** in `data/catalog/authors.json` if they are new.
2. **Commit the working copy** in `courses/community/<course>/`: `hole_01.json`-
   `hole_18.json`, with its `golf-patch` recipe if it has a build of its own.
3. **Credit it.** The editor cannot set `author`, so either let `--author` credit every
   hole, or add `"author"` by hand to the hole files that need another credit.
4. **Dry-run** and read the report: the 18 ids, their par and distance and credit, and
   the notes, such as attribute rows dropped below the visible terrain. Those rows are
   never seen, but a build made from the working copy still writes them, so the published
   holes and the course's own build differ there.

   ```bash
   golf-community course courses/community/<course> <course> --name "<Name>" --author <author> --dry-run
   ```

5. **Publish**: the same command without `--dry-run`. It writes
   `data/catalog/community/<course>/01.json`-`18.json` and the index.
6. **Check and commit together.** `golf-community check`, then `uv run pytest`; commit the
   18 frozen files and `data/catalog/holes.json` in one commit, since an index naming
   files that are not there fails the tests.
7. **Release the site.** It reads the catalog from its checkout, so the holes reach it
   with the next deploy.

To change a hole later, edit its working copy and run `course` again without `--name` or
`--author`: only the holes that changed get a new version, `<course>/07@2`. Passing
`--name` or `--author` corrects the listing in place.

### A single hole

1. **Register the author** in `data/catalog/authors.json` if they are new.
2. **Commit the working copy** in `courses/community/<author>/<slug>.json`. The slug is
   lowercase letters, digits and underscores, and names the hole: `island_green`.
3. **Credit it.** `hole` takes no `--author`; the file must name its own, added by hand
   until the editor can set it:

   ```json
   "author": "<author slug>",
   ```

4. **Dry-run** and read the report:

   ```bash
   golf-community hole courses/community/<author>/<slug>.json <author>/<slug> --dry-run
   ```

5. **Publish**: the same command without `--dry-run`. It writes
   `data/catalog/community/<author>/<slug>.json` and the index.
6. **Name it**: `golf-curate name <author>/<slug> "<Name>"`, which the rangefinder and
   the seed page show.
7. **Check and commit together**, as for a course: the frozen file,
   `data/catalog/holes.json` and `data/catalog/curation.json` in one commit.
8. **Release the site.**

To change it later, edit the working copy and run `hole` again: a changed hole is
`<author>/<slug>@2`, and a changed credit alone corrects the entry in place.

### Out of the default pool

A hole that loses what makes it work when drawn on its own, such as a pitch-and-putt
course's, is published out of the default pool, and tagged for what it is (ADR 0052,
[catalog.md](catalog.md), **The default pool**):

```bash
golf-community course courses/community/<course> <course> --name "<Name>" --author <author> \
    --out-of-default-pool --tag pitch_and_putt --dry-run
```

`--out-of-default-pool` writes `"default_pool": false` for every hole published, a
course's unchanged holes included, and `--tag` (repeatable) adds a tag to each; both go
to `curation.json` with the index, so commit the two together. The dry run lists the
holes out of the default pool. A later publish without the flag changes nothing: a hole
is put back in the default pool by editing its record. `--tag` refuses `new`, which
`golf-community new add` sets with its dated list.

Such a hole is drawn only by a seed whose settings `include` it, by tag, author, course
or lineage, or by the course mode playing its course. For part of a course, publish the
whole course out of the default pool and then clear `default_pool` on the holes meant
for every seed, or leave them all out and tag the ones a seed may ask for.

### Withdrawing

When a contributor asks for a hole to be taken down (ADR 0040), or for an editorial
reason (ADR 0045), `golf-community withdraw <owner>/<slug>` marks every version of its
lineage withdrawn and bumps the index version. No new seed draws it again; a seed that
already holds it keeps it, and shows the lineage's display name as curation gives it. A
new hole is rolled off too, with `golf-community new remove`. Commit the index and
release the site.

A withdrawn hole's content may be published again, under its own lineage or another, so
a later version can bring the lineage back. A hole is renamed that way, in one commit:

```bash
golf-community withdraw <owner>/<old_slug>
golf-community new remove <owner>/<old_slug>      # if it was new
git mv courses/community/<owner>/<old_slug>.json courses/community/<owner>/<new_slug>.json
golf-community hole courses/community/<owner>/<new_slug>.json <owner>/<new_slug>
golf-curate name <owner>/<new_slug> "<Name>"
golf-community new add <owner>/<new_slug>         # if it was new
```

The old lineage keeps its curation, and stays free for a different hole as its next
version.

### New holes

The newest community holes are tagged `new` in curation, which the `new_min` rule counts
(ADR 0042), and listed with the date each was added in `data/catalog/new_holes.json`.
`golf-community new` changes both together; only community holes can be new:

```bash
golf-community new list                       # oldest first, with how many of each par
golf-community new add <owner>/<slug>...      # tag and list them under today's date
golf-community new remove <owner>/<slug>...   # roll them off
```

A batch of new holes is usually added new, and jdharms rolls the oldest off by hand as
batches come in. The guarantee needs at least 2 new holes a nine in the pars a mode
draws, so `new list` counts them by par before any roll off. `check` reports a tag and
the list disagreeing, and a new hole that has been withdrawn. Commit `curation.json` and
`new_holes.json` together.

### Reaching players

A published hole is drawn only by a seed whose settings have `community` among their
`sources` (below). The site's generate form checks that source by default, beside the two
ROMs, with a switch to ask for at least 2 new holes a nine (ADR 0042, ADR 0044,
`request_from_state` in `server/forms.py`). The daily seed does not draw them.

The rangefinder lists each community course under its own group, and each author's loose
holes, by display name, under another, untransformed and without a stroke index
(`server/rangefinder.py`). A loose hole's permalink names it by slug
(`?course=community-author-c0004&hole=the_otter`), since an author's holes are numbered in
name order and a new one renumbers the rest; a number still finds a hole. Their images are rendered the first time the rangefinder asks
for them, so publishing needs no rehydrate.

## Pools

Community holes are a source of their own beside the two ROMs: they are in a seed's
pool only when its settings' `sources` name `community` ([manifest.md](manifest.md),
ADR 0044). Settings may name it alone. They need no ROM, so every checkout and the site
can load them without rehydrating anything. A hole out of the default pool is in it only
when the settings `include` it, or when a `vanilla_course` names its course, which plays
a community course's 18 holes as it does a vanilla course's (ADR 0052).
