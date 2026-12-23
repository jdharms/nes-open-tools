+++
status = "superseded"
date = 2026-12-23
area = "randomizer"
permanent = false
revisit_when = "a kind of hole other than derived needs an opt-in, or a hole needs to belong to more than one source"
drafted_by = "Claude"
supersedes = [23]
superseded_by = 52
+++

# Community holes are a source beside the two ROMs, and include names only derived holes

## Context

ADR 0023 gave settings two ways to choose holes. `sources` names the vanilla ROMs a
hole's data may come from, and must not be empty. `include` names the kinds of hole
added beside the vanilla ones, `derived` and `community`. A community hole has no ROM,
so it passes the `sources` check whatever the settings say, and enters the pool only
through `include`.

The two settings answer different questions, and community holes were filed under the
wrong one. Where a hole comes from (NES Open, Mario Open, a community submission) is
one question; every hole has exactly one answer. Whether a hole is a variant of another
is a second question: a forward-tee par 3 cut from an NES Open par 4 is still an NES
Open hole. Community holes went into `include` because they needed an opt-in when ADR
0023 was written, before the catalog held any.

The mismatch shows on the generate form, which lists community holes as a checkbox
among the sources (ADR 0042). With only that box checked, the form refuses with
`no_sources` instead of saying the pool is too small. Community-only seeds cannot be
filled yet, but they should become possible as submissions accumulate.

ADR 0023 turned down new values in `sources` partly because the site read them as the
ROMs a player has. It no longer does: a seed's required ROMs come from the holes it
drew (`required_roms` in `golf/randomizer/manifest.py`).

## Decision

A hole has a **source** and a **kind**, chosen by separate settings.

- **Sources are NES Open, Mario Open and Community**, and settings' `sources` holds any
  non-empty selection of them, each treated alike. A hole is in the pool only when its
  source is among the `sources`. A vanilla hole's source is its ROM; a community hole's
  is `community`; a derived hole's is its base's.
- **Kinds are original and derived.** Original holes are always in the pool. Derived
  holes enter it only when `include` names `derived`; `include` is empty by default, and
  `derived` is the only value it accepts.
- **A hole's kind and source are read from how the catalog stores it**: a ROM location,
  a base and a delta, or a hole file. No tag or curation record decides either.
- `exclude_tags`, drawability and families apply to every hole in the pool, whatever
  its source or kind.
- **Stored manifests keep their pools.** A manifest from before this record that
  includes `community` reads as having `community` among its `sources`, and one that
  does not reads as not having it, so every stored seed's pool is unchanged. The
  manifest schema gains a version for the new shape.
- **A request naming `community` in `include` is refused** with an error that points to
  `sources`.
- **The `new_min` rule (ADR 0042) needs `community` among the `sources`** in place of
  `include` naming it.
- **The generate form's community checkbox is a `sources` value** like the two ROMs.
  Choosing only it is allowed; when the pool cannot fill the course, the form shows its
  own notice, not `no_sources`.

## Rejected alternatives

- **Community holes stay in `include`, and empty `sources` is allowed when `include`
  names `community`.** It fixes the form's message but keeps one source in the wrong
  setting, and every reader of `sources` has to know about the exception.
- **A tag on every derived hole, excluded by default** in `exclude_tags`. A request
  that writes `exclude_tags` replaces the default rather than adding to it, so a request
  excluding only `expert` would draw derived holes without asking for them. A tag is
  also a curation edit made by hand, separate from how the hole is stored, so a derived
  hole published without its tag, or with no curation record, would be drawn by every
  seed. ADR 0023 rejected it for the same leak.
- **A tag on derived holes excluded whatever `exclude_tags` says, unless the request
  opts in.** The opt-in is `include` under another name, with the tag's leak added.
- **Reading `include: ["community"]` in a request as the `community` source.** It keeps
  the old meaning alive in new requests; mystery request files are few, and the error
  says what to write instead.

## Consequences

- Community-only seeds become possible once the pool can fill a course, with no further
  change to settings.
- A hole derived from a community hole fits without new rules: its source is
  `community` and its kind is `derived`.
- The pool reads a hole's source and kind apart. The catalog keeps `kind` as how a hole
  is stored (vanilla, derived or community), and gives each entry a `pool_source`.
  `INCLUDABLE` holds only `derived`.
- The seed page lists `community` among a seed's sources, so it needs a label beside the
  ROM titles.
- The daily seed's settings keep NES Open and Mario Open as their only sources.
- Request files and stored manifests that name `community` in `include` are read or
  refused as above; ADR 0042's condition for `new_min` changes accordingly.

## Sources

- ADR 0016, ADR 0023, ADR 0042; `docs/manifest.md`, `docs/catalog.md`,
  `docs/community_holes.md`
- `golf/randomizer/pool.py`, `golf/randomizer/manifest.py`,
  `golf/randomizer/catalog.py`, `server/forms.py`
- Session with jdharms, 2026-12-05: checking only the community checkbox on the generate
  form refused with `no_sources`; community holes made a source beside the two ROMs, and
  derived holes kept as an opt-in kind read from the catalog rather than a tag.
