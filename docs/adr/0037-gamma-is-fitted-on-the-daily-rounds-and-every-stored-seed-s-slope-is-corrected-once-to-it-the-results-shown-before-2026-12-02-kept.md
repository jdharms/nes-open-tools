+++
status = "proposed"
date = 2026-12-02
area = "site"
permanent = false
revisit_when = "a re-estimate's gamma on the daily rounds moves past about 0.35 or below 0.15, a par 3 Friday's field again separates far more or less than its slope says, or the field grows enough to rate each layout's spread"
drafted_by = "Claude"
supersedes = []
+++

# Gamma is fitted on the daily rounds, and every stored seed's slope is corrected once to it, the results shown before 2026-12-02 kept

## Context

ADR 0034 fits one gamma for every hole, `spread = 1 + gamma * (rating - 4)`, estimated on
every round the site holds. It came out at 0.443 on 2026-11-17, and a par 3 course rated
at slope 0.56 to 0.64.

Fifteen closed dailies (2026-11-17 to 12-01, 9 to 15 players each) showed that wrong. On
the clean Friday of 2026-11-27, whose course rating was right, the field separated as a
slope of 0.86 would say, against 0.64 stored. Dividing by too small a slope turned a
strong player's good par 3 round into a differential of -20 to -25, often with an
exceptional score reduction on top; the inflated index then overcharged them every other
day. The strongest regular scored 3.1 strokes worse than his index on full courses from
then on and took 38% of his steady-state net matches, and the stronger player of a pair
took 49%, against the 55% target.

The hole model itself is right about par 3s across all of the site's rounds. What
differs is who plays: across every round, players up to index +45 make spread climb
steeply with difficulty, by blowups on long holes. The daily field, from about -16 to
+15, separates much more evenly across pars. Fitted to predict the daily rounds, with the
ratings still fitted on every round, gamma is 0.258; on every round, 0.378.

Players accept large changes while the dailies are new, and the low mark's caps, which
need 20 counted rounds, were days from locking in the inflated indexes for a year.

## Decision

**Gamma is the competitive field's.** `golf-ratings estimate` fits the variances on every
round, then gamma alone to predict the daily rounds' hole scores (`fit_gamma` with
`daily_only`), reporting both. The parameters file holds 0.26.

**Every stored seed's spreads are corrected once**, by migration 15: a hole's spread
becomes `1 + (0.26 / its run's gamma) * (spread - 1)`, which is the spread the run's own
ratings give at 0.26, and the seed's slope their mean. Course ratings and stroke indexes
stay as stored, so no ROM changes. This is the deliberate migration ADR 0034's
Consequences foresee; otherwise a seed's ratings are still never redone.

**Indexes are recomputed; what was shown before 2026-12-02 is kept.**

- Every counted round's step (adjusted gross, differential, cut, index and low mark
  after) is scored again at startup, replaying each player's counted rounds under the
  corrected slopes and the current index rules.
- Before the cut-over day, 2026-12-02, the first daily scored under the correction, every
  card, net card, standing, match and skin stays as shown, and so does the index each
  round was scanned at.
- From 2026-12-02 on, a round's stored index is the replay's, that day's cards are filled
  again and its results rescored. Its day was still open, so no final result changed.
- A card once filled is never filled again, so a round restored on a day before the
  cut-over keeps its card. A round taking over a voided round's card fills it afresh.

**A run fitted at another gamma rates new seeds at the parameters' gamma** until the next
refit replaces it, the same correction as the migration's.

**The low mark counts only indexes held from a player's 8th counted round**, once the
starting index has faded (`low_from_round`). Before, a weak newcomer's early indexes,
pulled toward scratch, became their low mark, and the caps would have held them 10
strokes under their play.

## Rejected alternatives

- **A spread for each layout** (implementation task 34). Held-out prediction was
  slightly worse at every shrinkage tried: 144 layouts are too many for 521 rounds, and
  par 3s were not a hole-by-hole problem.
- **A spread for each par.** It fixes the par 3 courses but rates every hard Saturday at
  slope 1.0, wrong the other way, and predicts held-out holes no better.
- **Correcting only going forward.** The inflated differentials would count for ten more
  rounds and set low marks that hold for a year.
- **Re-rating every seed from today's model.** It also moves course ratings, which have
  drifted about a stroke since the first run, so 147 of 185 handicaps and one past winner
  would change, against none for the slope alone.
- **Scoring past days again under the correction.** It would change 63 to 71 past
  handicaps and one winner. Results players were shown stay (jdharms).
- **Keeping today's daily on the old numbers.** Cards after the deploy would mix a
  corrected index with the old slope, or need a frozen index for one day.

## Consequences

- **A par 3 course rates at slope about 0.75 to 0.8**, and full courses change little: a
  hard Saturday's slope falls from about 1.2 to 1.13.
- **The stored differentials of rounds before 2026-12-02 no longer reproduce from the
  index their card shows.** Each was scored again from the replay's index, which the
  round's `index_before` does not hold; the card keeps the index the player saw.
- **A past card is not reproducible from its seed's stored ratings**, whose slope the
  correction changed; it keeps what it showed.
- **Gamma should be checked against the dailies** at each re-estimate: the field's own
  separation is what slope is for, and the gap between the two fits shows how far the
  site's other rounds pull.
- **The strongest regular's index moved from -15.7 to -14.6** on the 2026-12-02
  database, and a weak newcomer's low mark from about +4 to their own level.

## Sources

- Analysis of the production database of 2026-12-02 with jdharms (session 9e833942):
  per-day empirical slopes, the Friday differentials against each player's own, the
  spread structures compared by held-out prediction, and a replay of every daily under
  each remedy.
- `docs/competitive/design.md` (Fitting, The handicap index), `docs/competitive/data_model.md`
  and ADR 0034.
- The code: migration 15 in `server/migrations.py`, `correct_slopes` in
  `server/dailies.py`, `restep_on` in `server/round_indexes.py`, `fit_gamma` in
  `golf/ratings/estimate.py`.
