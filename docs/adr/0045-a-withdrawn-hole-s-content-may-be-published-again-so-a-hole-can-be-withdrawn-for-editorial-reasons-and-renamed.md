+++
status = "accepted"
date = 2026-12-06
area = "randomizer"
permanent = false
revisit_when = "a withdrawal for consent is undone by publishing its content again by mistake"
drafted_by = "Claude"
supersedes = []
+++

# A withdrawn hole's content may be published again, so a hole can be withdrawn for editorial reasons and renamed

## Context

ADR 0040 made withdrawal the answer to a contributor's request to take a hole down, and
publishing refused any content identical to a withdrawn entry, so a takedown could not be
undone by publishing the same hole again. A published id never changes (`docs/catalog.md`,
guarantee 2), so a hole's slug is fixed once it is committed.

The first batch of community holes (2026-12-05) published `c0001/forced_carry`, whose
point is a forced layup: the slug says the opposite of the hole. Its display name can be
corrected in curation, but the slug stays in hole ids, seed manifests and the
Rangefinder's permalinks. Renaming it means withdrawing the lineage and publishing the
same content under a new slug, and the refusal ruled that out. Nor did the refusal
protect a takedown much: content that differs by a tile could always be published again,
even into the withdrawn lineage.

## Decision

- **A hole may be withdrawn for an editorial reason** as well as at its contributor's
  request; `golf-community withdraw` serves both.
- **A withdrawn entry's content may be published again, under any lineage.**
  `golf-community hole` and `golf-derive` compare a new hole only against live entries.
  No two live entries may hold the same content, except a lineage's older version
  coming back as its next, as before.
- **A hole is renamed** by withdrawing its lineage and publishing its working copy under
  the new slug in the same commit, with its curation, new tag and display name moved to
  the new lineage (`docs/community_holes.md`). The withdrawn lineage keeps its curation,
  and stays free for a different hole as its next version.

## Rejected alternatives

- **Renaming an id in place, or aliasing one id to another.** Breaks guarantee 2: stats
  and stored seeds join on hole ids, and an alias would have to be honored everywhere an
  id is read.
- **Keeping the refusal and changing the content by a tile to get past it.** Puts a
  meaningless edit into the hole, and shows the refusal guards nothing a determined
  publisher cannot get around.
- **A dedicated rename command.** Withdraw, publish and `golf-curate` already do it in
  three steps, for a rare event.

## Consequences

- A consent takedown can be undone by publishing its content again; only jdharms
  publishes, and the record of consent stays outside the repository (ADR 0040).
- Two catalog entries, one withdrawn, may share a content hash. What is keyed by hash
  takes that in its stride: the stored seed data (`hole_data`, `INSERT OR IGNORE`), the
  rendered Rangefinder images, and the ratings model's terrain and pin terms, which pool a
  renamed hole's plays with its old id's while its layout term, keyed by id, starts
  fresh. The admin ratings page labels a shared hash with one of the two ids.
- Seeds that drew the withdrawn id show that lineage's display name from curation as it
  stands, and whatever the lineage is later used for.

## Sources

- Session 2026-12-06, renaming `c0001/forced_carry`: the refusal in
  `golf/randomizer/community.py` and `golf/randomizer/derive.py`, and what keys on content
  hashes.
