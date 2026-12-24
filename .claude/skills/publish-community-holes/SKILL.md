---
name: publish-community-holes
description: >
  Walking jdharms through adding community holes to the randomizer catalog, one step at
  a time, from hole files they have dropped into courses/community/: consent, the author
  registry, crediting the file, the golf-community dry run and publish, the display name,
  marking the new holes and rolling old ones off, the checks, the commit, the release and
  pairing the author's site account. Use whenever jdharms says they are adding,
  publishing or updating community holes or a community course, a new file appears under
  courses/community/, a contributor asks for a hole to be withdrawn, or jdharms wants to
  change which holes are new.
---

# Publishing community holes

jdharms drops hole files into `courses/community/` and decides; you find what is new,
offer each command, run it once they say yes, and say what comes next. Walk every step
in order, every time, even ones that look already done: the point of this skill is that
nothing is missed. Keep a short checklist in your replies so jdharms can see where the
batch stands.

The reference is `docs/community_holes.md`; the decisions behind it are ADR 0040
(consent), ADR 0041 (author slugs, the registry, pairing) and ADR 0027 (the catalog
entry). Commits are jdharms's to write, and so is every word players read: a display
name is jdharms's choice, never yours to suggest.

## 0. Find what is new

```bash
git status --short --untracked-files=all courses/community/
jq -r '.holes | keys[]' data/catalog/holes.json | grep -v '^nes_\|^jp_'
jq '.authors' data/catalog/authors.json
```

Sort each file into one of these, and tell jdharms what you found before going on:

- **A loose hole**: `courses/community/<author>/<slug>.json`, lineage `<author>/<slug>`.
- **A course**: `courses/community/<course>/hole_01.json`-`hole_18.json`, lineage
  `<course>/01`-`18`; the "A course" section below says what differs.
- **A new version** of a lineage already in the index: the same steps, but the author
  is registered and the hole named already; say so at those steps rather than skipping
  them.

Course and hole slugs are lowercase letters, digits and underscores (`[a-z0-9_]+`),
and name the course or hole (`island_green`); ask jdharms for one rather than inventing
it. Author slugs are different: see step 2. jdharms may drop a loose hole in a folder
named for the person (`courses/community/<handle>/`); that is fine, and step 2 moves it.

## The steps, for each loose hole

1. **Consent.** Ask jdharms to confirm the contributor has agreed to the contribution
   policy and that they have it on record. The record lives outside the repo (ADR 0040):
   never ask to see it or write it down. Do not go on without a yes.
2. **Author.** An author's slug is a plain number, `c0001`, `c0002`, ..., never their
   handle: the slug is permanent in hole ids, seeds and paths, while the name the site
   shows comes from `data/catalog/authors.json` and can change any time, so a
   contributor can leave a username behind. `c0000` is reserved, a nod to Nintendo as
   the original author, and is never assigned; `c0001` is jdharms.
   - Ask jdharms who made the hole, and look them up by name in `authors.json`.
   - A new author gets the next number after the highest in the file, never one used
     before (an author whose holes were all withdrawn keeps theirs). Ask jdharms for the
     display name and add `"c00NN": {"name": "<name>"}`.
   - Put the working copy at `courses/community/<cNNNN>/<slug>.json`, moving it there
     (`git mv` if it is tracked) when it was dropped somewhere else.

   When you name a slug to jdharms, give the name beside it (`c0003`, Pines Fan).
3. **Credit the file.** The editor cannot set `author`, so check the file has
   `"author": "<slug>"` at its top level (`jq .author <file>`); offer to add it if not.
   The working copy is committed with the rest.
4. **Dry run**, and go through the report with jdharms: the id, par, distance, credit,
   and every note (attribute rows dropped below the visible terrain, for one).

   ```bash
   uv run golf-community hole courses/community/<author>/<slug>.json <author>/<slug> --dry-run
   ```

   A refusal names what is wrong; explain it and let jdharms fix the hole in the editor.
5. **Publish** only when jdharms says to. Say first that this is permanent: once it is
   committed, an id and its frozen file never change or go away; a mistake is mended
   with a new version or a withdrawal. It is the same command without `--dry-run`.
6. **Name it.** Ask jdharms for the hole's display name, which the Rangefinder and the
   seed page show, then run:

   ```bash
   uv run golf-curate name <author>/<slug> "<Name>"
   ```

   Ask whether it belongs in a family (`golf-curate family`); usually it does not.
7. **Mark it new, and roll off.** New holes are the ones the generate form's "guarantee
   new holes" switch asks for, 2 a nine (ADR 0042). Show jdharms the list first:

   ```bash
   uv run golf-community new list
   ```

   Ask whether to mark the batch new (usually yes) and whether to roll any of the
   oldest off (usually not for one hole; perhaps for a big batch). Before any roll off,
   say how many of each par would be left: the switch fails unless the new holes can
   give each nine 2 in the pars a mode draws, so at least 4, and 4 par 3s for the par 3
   mode. Then, with jdharms's yes:

   ```bash
   uv run golf-community new add <author>/<slug>...
   uv run golf-community new remove <owner>/<slug>...
   ```

8. **Check.** `uv run golf-community check`, then `uv run pytest`. Every failure must
   be fixed before the commit. Read a failure before changing anything: a golden that
   generates from the live catalog can move when a hole is published (ADR 0023).
9. **Commit.** List what goes in one commit for jdharms to write: the working copy,
   `data/catalog/community/<author>/<slug>.json`, `data/catalog/holes.json`,
   `data/catalog/curation.json`, `data/catalog/new_holes.json`, and
   `data/catalog/authors.json` if it changed. An index
   that names a file the commit leaves out fails the tests.
10. **Release.** The site reads the catalog from its checkout, so the hole reaches
   players with jdharms's next deploy (`docs/deployment.md`). No `golf-rehydrate` is
   needed: the Rangefinder renders a community hole the first time it is asked for.
   Suggest they look it up in the Rangefinder once it is live.
11. **Pair the author.** End every walk-through, for any author, new or not, with a
    one-line reminder: once the release is live, check `/admin/authors` that each author
    in the batch is paired with their site account, and pair any that are not from the
    account's page under `/admin/users`. You cannot see the site's database, so never
    assume the pairing is done. It has to wait for the release, because the site only
    offers slugs its deployed registry lists.

With several holes, do steps 1-3 for all of them, then dry-run, publish and name each,
mark the batch new and settle any roll off in one go, and finish with one check, one
commit, one release and the pairing reminder.

## A course

The same steps, with these differences:

- Step 3: `--author` credits every hole; a hole that needs another credit names its own
  `author` in its file.
- Steps 4 and 5: the first time, it needs a name for the course listing, which jdharms
  gives; a later run without `--name` or `--author` republishes only the holes that
  changed.

  ```bash
  uv run golf-community course courses/community/<course> <course> --name "<Name>" --author <author> --dry-run
  ```

- Before step 4, ask whether every hole belongs in random draws. A course meant to be
  played only whole, such as a pitch-and-putt course, or one whose holes jdharms wants
  only some of in the pool, publishes with `--out-of-default-pool`, and usually a
  `--tag` naming what its holes are (`pitch_and_putt`), so broad includes can exclude
  them (ADR 0052; `docs/community_holes.md`, "Out of the default pool"). The flags write
  `data/catalog/curation.json` in the same step, and the dry run lists the holes left
  out. For part of a course, clear `default_pool` on the chosen holes afterwards, with
  jdharms's list.
- Step 6 does not apply: a course's holes are listed by number.
- Step 7: ask jdharms whether the course's holes are new at all, and which; 18 new holes
  at once would crowd out every other new one.
- Step 7: a hole out of the default pool counts toward the new-holes guarantee only in
  seeds that include it, so leave such holes off the new list unless jdharms says.
- Step 8: the 18 files under `data/catalog/community/<course>/` and the index, and
  `data/catalog/curation.json` when the flags wrote it.

## Changing or withdrawing a published hole

- **A new version**: jdharms edits the working copy and you run the same steps; the
  result is `<lineage>@2`. To revert a bad version, put the earlier content back in the
  working copy and publish it, which makes the next version. A change to `author` alone
  corrects the entry in place, with no new version.
- **A withdrawal**, when a contributor asks (ADR 0040) or jdharms withdraws a hole for
  an editorial reason (ADR 0045): `uv run golf-community withdraw <lineage> --dry-run`,
  then without `--dry-run` once jdharms says. It withdraws every version of the lineage;
  seeds that already hold it keep it. If it is new, roll it off too (`golf-community new
  remove`), which `check` would otherwise report. Then steps 8-10, and step 7's par
  count, since a withdrawal can leave too few new holes. A withdrawn hole's content may
  be published again, so a later version can bring the lineage back.
- **A rename**, when a slug is wrong: withdraw the old lineage as above, `git mv` the
  working copy to the new slug, and publish, name and (if the old one was new) mark it
  new as steps 4-7 do, all in one commit (`docs/community_holes.md`, "Withdrawing").
  Leave the old lineage's curation alone unless jdharms says otherwise; it stays free
  for a different hole as its next version.
