+++
status = "accepted"
date = 2026-12-03
area = "site"
permanent = false
revisit_when = "the health page's B4 lists a player the caps would hold who is not in a slump, a player's index rises sharply after a run of good rounds with no reason found, or the field grows past people the admin knows"
drafted_by = "Claude"
supersedes = []
+++

# The caps above the low mark are off: the low mark is kept and shown, and limits no index

## Context

ADR 0034 adopted the World Handicap System's caps above the low mark: past 3 strokes over
the lowest index a player held in 365 days, a rise in index counts half, and it never
passes 5 over. They are there to stop a player raising their index on purpose, and they
bind once a player has 20 counted rounds.

The par 3 slope error (ADR 0037) showed what they do with a rating error. The low mark
is the minimum of a player's indexes, so it takes the moment rating errors flattered them
most, and the caps then hold it for a year. Best 8 of 10 already keeps a round a rating
error flatters and drops one it hurts. The par 3 Fridays' inflated differentials were
days from becoming low marks when the correction landed; on 2026-12-03 every Sunday
Classic round of a player with 10 rounds was in their best 8, Sunday playing about 4.7
strokes easier than rated, so the first low marks would again be set by a rating error.

Nobody had a low mark on 2026-12-03: the most counted rounds was 16, with 9 players at
15 or more. The players are known to the admin, every round shows on the admin pages,
and their indexes are mostly falling as they improve: nothing suggests anyone raising
theirs.

## Decision

**The caps are off.** `IndexRules.caps`, false in `golf/ratings/data/parameters.json`,
turns off both caps; `soft_cap` and `hard_cap` keep their numbers for when they are
turned on.

**The low mark is still kept.** Every step stores it as before (`low_mark` in
`round_indexes`), under the same rules (`low_min_rounds`, `low_window_days`,
`low_from_round`), and the admin user page shows it, with a note that the caps are off.

**The health page's B4 lists whom the caps would hold** while they are off: an index
more than the soft cap over its low mark. That list is the evidence for turning them
on.

No stored step changes: the caps had never bound, since no player had a low mark. Steps
from now on carry the new rules' hash.

## Rejected alternatives

- **Keeping the caps and correcting ratings when an error is found.** A correction then
  needs a replay of every step after it, as ADR 0037's did, to undo low marks set by the
  error. The caps make each rating error last a year unless someone does that work.
- **A shorter window, or a low mark from a smoothed index.** Both soften the caps without
  removing the reason to have them now: there is no evidence of the behavior they guard
  against, and their numbers would be tuned on a field of 18.
- **Setting `soft_cap` and `hard_cap` to null.** It turns the caps off as well, but loses
  the numbers and gives B4 no soft cap to list against.

## Consequences

- An index follows a player's rounds wherever they go, including up. A player who
  slumps or plays worse on purpose rises with no limit; B1 and B4 on the health pages,
  and the admin user pages, show both.
- A rating error lasts only as long as the rounds it touched stay in a player's best 8
  of 10, so a correction needs no replay to undo a low mark.
- Turning the caps on is a parameters change, `caps` to true. Low marks are already
  stored, so the caps bind from the next round each capped player scans; B4 shows
  beforehand whom they will hold.

## Sources

- Discussion with jdharms on 2026-12-03, after the review of the ratings health pages:
  rating errors that differ between players, the rules that amplify them, and the low
  mark's timing.
- The production database of 2026-12-03 (`golf_site.db`): counted rounds per player,
  exceptional cuts by theme and each theme's share of rounds kept in a best 8 of 10.
- ADR 0034 (the caps), ADR 0037 (the par 3 slope correction),
  `docs/competitive/design.md` (Integrity), `docs/competitive/ratings_health.md` (B4).
- The code: `capped` in `golf/ratings/index.py`, `IndexRules` in
  `golf/ratings/params.py`.
