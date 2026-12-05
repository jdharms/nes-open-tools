+++
status = "accepted"
date = 2026-12-05
area = "randomizer"
permanent = false
revisit_when = "players ask for a different number of new holes per nine, the new holes are too few to fill a mode's pars, or rolling holes off by hand becomes a chore"
drafted_by = "Claude"
supersedes = []
+++

# Settings may ask for at least so many new community holes on each nine

## Context

Community holes enter a seed's pool only when its settings `include` them (ADR 0023).
They will come in batches, a handful at a time against roughly 150 vanilla holes, and a
seed that includes them will often draw none of the latest. Players who want to play
what was just submitted need a way to ask for it, and as the community pool grows,
"some community holes" stops meaning "the new ones". ADR 0025 lets settings hold one
course mode and at most one expert cap, which is a general `count` rule over holes
curation tags `expert`; a selector can match any tag.

## Decision

- **Curation tags the newest community holes `new`.** Only community holes carry it.
  `data/catalog/new_holes.json` lists each with the date it was tagged, and
  `golf-community new add/remove/list` changes the tag and the list together;
  `golf-community check` reports any way they disagree, a tagged hole that is not a
  community hole, and a new hole since withdrawn (`golf/randomizer/new_holes.py`).
- **jdharms rolls holes off by hand.** A batch is usually added new; when a big batch
  comes in, the oldest are rolled off. Nothing expires on a date.
- **A public rule, `new_min`,** `{"rule": "new_min", "per_nine": N}` with N from 1 to 9,
  holds that each nine has at least N new holes. It expands to
  `{"rule": "count", "where": {"tag": "new"}, "scope": "each_nine", "min": N}`.
- **Settings may hold at most one, never with a vanilla course**, and only when their
  `include` names `community`, since only community holes are new; `Settings` refuses it
  otherwise.
- **No fallback.** When the pool cannot give each nine N new holes in the par mix drawn,
  generation fails as for any rule the pool cannot meet, and the generate form shows its
  own notice for it.
- **The generate form** lists community holes as a checkbox among its sources, on by
  default, and has a "guarantee new holes" switch for 2 a nine, off by default, read only
  with the checkbox. A vanilla course ignores both. `NEW_MIN_PER_NINE` in
  `server/forms.py` is the form's N.

## Rejected alternatives

- **At least so many community holes of any age.** Fine with a handful, but once the pool
  holds dozens it no longer brings up what was just submitted, which is what players
  want to see.
- **New by publish date, expiring after a fixed time.** Needs no bookkeeping, but a lone
  hole would drop out on schedule even when nothing newer has come, and a large batch
  would not push older ones out.
- **The tag without the dated list.** The order to roll holes off in would have to be
  dug out of git history.
- **Derived holes as new too.** A forward tee is drawn only in the short modes, so the
  guarantee would hinge on a kind the player did not choose.
- **A best-effort minimum**, as many new holes as fit. Needs a soft rule the solver does
  not have, and a seed would silently fall short of what the switch promised.
- **Weighting new holes up in the draw.** Changes every seed's odds rather than one
  player's choice, and promises nothing per nine.
- **The general `count` rule in settings.** Opens the whole rule vocabulary to requests,
  which ADR 0025 kept to named public rules.

## Consequences

- `golf-randomize rules` lists `new_min`; request files and the mystery page can use it.
- Each batch of community holes is also a curation edit, and rolling holes off is
  another, so a seed string draws a different course afterwards, as with any curation
  edit; seeds already made are stored and do not change.
- The guarantee needs at least 2 new holes a nine in the pars a mode draws; with too few,
  or the wrong pars, the switch fails with its notice. `golf-community new list` counts
  them by par to decide what to roll off.
- A stored seed's page shows nothing of the minimum; its draw rule still reads only the
  expert cap.

## Sources

- ADR 0023, ADR 0025; `docs/manifest.md`, `docs/community_holes.md`
- `golf/randomizer/rules.py`, `golf/randomizer/new_holes.py`,
  `golf/randomizer/manifest.py`, `server/forms.py`
- Session with jdharms, 2026-12-05 (6ef41fe3-1a16-4123-9344-c3c247c739d3): first two
  switches for community holes, then the switch made a guarantee of new holes, tagged
  on community holes only, with a dated list and rolling off by hand; curation edits
  are meant to be routine.
