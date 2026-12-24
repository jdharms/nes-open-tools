+++
status = "accepted"
date = 2026-12-23
area = "randomizer"
permanent = false
revisit_when = "a hole needs a state between the default pool and included-only, such as holes only a course mode may play, or set pieces left untagged make broad includes draw holes their seeds did not want"
drafted_by = "Claude"
supersedes = [44]
+++

# Curation may leave a hole out of the default pool, and settings include holes back by kind or by selector

## Context

A community contributor has made a pitch-and-putt course: one terrain with 18 tee boxes,
played bottom to top, each hole showing the next green, with rows above the green
dropped on the early holes so the green and pin fit on screen. It is meant for a wedge
and a putter. Its holes are ordinary community holes to the catalog, but drawn one at a
time into a random course they lose what makes them work. It should be playable whole,
as a course mode plays a vanilla course, and stay out of random draws.

Georgia Pines, not yet published, raises the same question for part of a course: some of
its holes may belong in the random pool and the rest only in the course.

The pool (ADR 0044) is the newest live version of each lineage whose source is among the
settings' `sources`, of an original kind or a kind `include` names, that curation leaves
`drawable` and that carries no excluded tag. Every seed draws from it, the course mode
included, which asks for one course's holes by slot. So:

- `drawable: false` would keep the holes out of the course mode as well. No curation
  record sets it, and the pool is its only reader; its documented meaning, retiring a
  lineage, is covered by withdrawal (ADR 0040, ADR 0045).
- A tag excluded by default puts the burden on every request: one that writes its own
  `exclude_tags` replaces the default and draws the holes. ADR 0023 and ADR 0044 rejected
  it for that leak.
- `include` names kinds, and only `derived`. Nothing can bring back a chosen set of
  holes.

A hole being left out of the default pool says nothing against it. It is not part of
what a seed draws unless the seed asks for it.

## Decision

**Curation's `drawable` is replaced by `default_pool`.** It is per lineage, true when
absent; `"default_pool": false` leaves the lineage out of the pool unless a seed's
settings include it. Withdrawal stays the only way to stop a hole being played at all.

**`include` takes selectors as well as kinds.** A selector is an object naming what a
hole must be, in the vocabulary of a rule's `where` (`golf/randomizer/compose.py`):
`tag`, `author`, `course`, `kind`, `lineage`. Every field must match, and a field given a
list matches any of it. The string `"derived"` stays, meaning `{"kind": "derived"}`.

```json
"include": ["derived", {"tag": "pitch_and_putt"}, {"author": "c0004"}]
```

**The pool** is each lineage's newest live version whose source is among the `sources`,
and which is either in the default pool and of an original kind, or matched by an
`include`; less the holes with an excluded tag. An include adds holes only from the
`sources`, and an excluded tag wins over an include.

**A course mode plays its course whole.** Its own course's holes enter the pool whatever
their `default_pool` and tags; only withdrawal keeps one out. It needs no `include`. The
course mode is the one that plays a vanilla course today, taking community courses too.

**Set pieces are tagged.** A hole made to be played only as part of its course, such as
the pitch-and-putt holes, is published with `default_pool: false` and a tag naming what
it is (`pitch_and_putt`), so a seed including an author's or a course's holes broadly can
exclude it by tag.

**Unchanged from ADR 0044:** a hole's source is NES Open, Mario Open or Community, read
from how the catalog stores it, and `sources` is any non-empty selection of them, each
treated alike. A hole's kind is original or derived, also read from the catalog; derived
holes are out of the pool unless included. A request naming `community` in `include` is
refused, and a stored manifest of schema 4 to 7 that does is read as naming it among its
`sources`. `new_min` needs `community` among the `sources`.

**The manifest schema gains a version** for `include`'s new shape. A stored manifest's
`include` of kinds reads as it did, and no stored seed's pool changes.

## Rejected alternatives

- **`drawable: false`, with the course mode skipping it.** It keeps the holes out of
  random draws and lets the course play them, but nothing else could bring a chosen set
  back, such as part of Georgia Pines in one seed, and "not drawable" misdescribes a hole
  a seed can include.
- **A tag excluded by default.** A request that writes `exclude_tags` drops the default
  and draws the holes. A wrong request is the player's mistake to find; a missing
  curation record is the publisher's, caught before release.
- **Each such course its own source**, named in `sources` only by its course mode. It
  cannot leave out part of a course, `sources` would mix courses with ROMs, and the fact
  would sit on the course instead of on each hole.
- **`opt_in`, `held_back`, `set_aside`, `shelved`, `reserved` or `unlisted`** for the
  field. The first four suggest something is wrong with the hole; `reserved` already
  describes a withdrawn id, and the rangefinder lists the holes `unlisted` would hide.
- **`"pool": "include_only"`**, a state with room for more. No third state is in sight,
  curation can be reshaped without touching a stored seed, and `pool` reads like the
  unrelated pool source.
- **The course mode excluding tags like any seed.** Settings excluding `pitch_and_putt`
  with the pitch-and-putt course would fail to generate; a course mode is the course,
  whole.

## Consequences

- A course can be published to be played only whole, and part of a course can be left
  out of random draws, with no change to sources.
- Publishing gains an option to write `default_pool: false` for the holes it publishes,
  in the same step, since a forgotten record puts them in every pool with community
  among its sources. `golf-community check` and the dry run report which holes are out of
  the default pool.
- A `new` tag on a hole out of the default pool counts toward `new_min` only in seeds
  that include it.
- Families apply to included holes as to any other.
- The course mode's form lists community courses beside the vanilla ones, and its name
  on the site may need to change.
- "Drawable" in the sense of a lineage's newest live version is reworded to "live" in
  the docs, so the word is not left meaning two things. `docs/catalog.md`'s curation
  table and `docs/manifest.md`'s pool step describe `default_pool`.
- The daily seed and the generate form offer no selectors; they reach the holes only
  through the course mode.

## Sources

- ADR 0023, ADR 0040, ADR 0044, ADR 0045; `docs/catalog.md`, `docs/manifest.md`,
  `docs/community_holes.md`
- `golf/randomizer/pool.py`, `golf/randomizer/curation.py`, `golf/randomizer/rules.py`,
  `golf/randomizer/compose.py`, `golf/randomizer/manifest.py`, `server/forms.py`
- Session with jdharms, 2026-12-23: a community pitch-and-putt course to be played as a
  course but never drawn, Georgia Pines likely to have only some holes in the pool, and
  the choice that a missing curation record (the publisher's mistake) is a better leak
  than a request that forgets an exclusion (the player's).
