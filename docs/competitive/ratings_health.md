# Competitive play: ratings health

> **Note**: This document was written by Claude, from a planning session with jdharms on
> 2026-12-02, after that morning's analysis found par 3 courses' slopes far too small
> (ADR 0037). It plans admin pages that show whether the course ratings, slopes, indexes
> and handicaps behave as [design.md](design.md) intends, and flag what does not.
> Phases 1 to 3 are built (tasks 54 to 56 in
> [implementation_plan.md](implementation_plan.md)); phase 4 is planned.

The ratings health counts on `/admin` (task 39) say whether the pipeline runs: seeds
rated, cards filled, today's refit written. Nothing says whether its numbers are right.
The par 3 slope error was found by hand, from a database copy, three weeks after the
first par 3 Friday skewed indexes. These pages run the same checks every day, so an
error like it shows on the second day it happens.

The pages are for the admin and are checked by hand. An alert to Discord is for later,
and so are integrity checks (design.md, Integrity; task 28).

## What every check follows

- **An expected value and its noise.** A field is 9 to 15 players, so one day's numbers
  are noisy. Every check states what healthy is, shows its value with its standard
  error, and flags only beyond about 2 standard errors.
- **Persistence.** A day-type check flags only on 2 or more days, and a player check only
  on 5 or more rounds.
- **By day type.** The par 3 error lived in one weekday's theme, and pooling every day
  hid it. Checks on ratings are grouped by the day's theme.
- **A minimum sample.** Below it a check shows *not enough data*, not *healthy*.
- **Flags inform.** Nothing is changed by a check; each flag links to the day or player
  behind it.

Each check's status is `ok`, `warn`, `alert` or `insufficient`. A section's status is its
worst check's, `insufficient` counting below `ok`.

## Notation

For a card on day *d* by player *p*: adjusted gross *G* (each hole no worse than a net
double bogey, as stored with the round's step), the seed's stored course rating *CR*
and slope *S* (on the model's scale: strokes an index point adds over 18 holes), the
index the card was scored with *I*, and the round's stored differential
*D = (G − CR) / S*, before any exceptional cut.

Every check that sets a gross against *CR*, *S* and an index or skill made of
differentials uses *G*, not the raw gross. The raw gross carries the strokes the cap took
off, mostly a weaker player's: on the synthetic field, at a quarter of a stroke a round
per index point over scratch, they flag healthy players in B1, high-index players as
indexes too low and strong ones as too high against a field pushed up, and push A2 above
0. A5 compares raw hole scores with the holes' ratings, which the model fits on raw
strokes.

**Skill from elsewhere**, *x(p, d)*: the mean of *p*'s differentials on days whose theme
is not *d*'s, needing 4 or more. It is the player's level measured on other courses,
so a day type's own error does not feed back into it. With 4 or more such rounds its
noise is small against the field's spread of skills (indexes from about −18 to +14),
so the fit below is not corrected for it.

**Steady state**: a card whose player had 8 or more counted rounds before it, when the
starting index has faded (design.md, New players).

## What to show

### A. Course ratings and slopes

**A1. Realized slope.** On each day, the field's adjusted gross fitted on skill from
elsewhere, *G = a + b·x*, by least squares over the cards with *x*, needing 6. The
ratio *b / S* is how much the day separated players against how much its slope says.
Healthy is about 1:
full days ran 0.94 to 1.08 after the slope correction, and the par 3 Fridays before it
ran 1.35 to 2.1.

Each theme played in the last 28 days is judged, on its last 6 days of the last 60,
combined by inverse-variance weights. It warns beyond 0.15 from 1, and alerts beyond
0.30, either only when also beyond 2 standard errors and on 2 or more days.

A theme is its stored name. A retired or renamed theme drops off the page 28 days after
it was last played, and its status with it. A request tuned under the same name keeps
its series: for up to 6 of its days the combined figure mixes the old settings and the
new, while each day's page judges the day alone.

**A2. Realized course rating.** On each day, the mean of *G − CR − S·x* over the cards
with *x*: how many strokes harder the day played than its course rating says, against
the same players' other rounds. Healthy is about 0. Each theme combines as A1 does. It
warns beyond 1.5 strokes, and alerts beyond 3, either only when also beyond 2 standard
errors on 2 or more days.

Through the changeover to model version 2 (ADR 0039), A2 reads about 1 to 2 strokes
below 0 on every day, and B1's residuals sit as far below their usual level. Seeds rated
from 2026-12-04 on rate 1 to 2 strokes higher, as the learning curves make the
reference holes easier, while a player's skill from elsewhere and index still rest
mostly on differentials against the old ratings. The offset fades as each player's last
10 dailies come onto seeds the new model rated: about 10 dailies for a regular, longer
for one who plays rarely. It barely moves A1: a hole rated 0.08 strokes higher has a
spread only about 0.02 larger.

**A3. Rating drift** (phase 4). Each daily's stored course rating and slope against what
the latest run rates its seed now. Healthy drift is small and of either sign; a mean
drift of one sign across seeds (the wind term's creep of about a stroke in November) or
one seed moving far is flagged.

**A4. Run stability** (phase 4). Run to run, the 8 vanilla courses' ratings and the
fixed terms. A jump in a reference course or a coefficient past a threshold is flagged.

**A5. Holes** (on the day's page). Each hole's field mean of strokes against what each
player's index predicts, *rating + spread·I/18*, with its standard error; a hole beyond
3 standard errors of the day's mean is flagged.

**A6. Untested holes** (phase 4). How many of a new seed's holes have a layout, terrain
or pin no round has played, so are rated from the baseline.

### B. Player indexes

**B1. Score against index.** A steady-state card's residual *R = G − (CR + S·I)*:
strokes over what the index predicts. With the best 8 of 10 differentials, the field's
mean residual is a stroke or two above 0. Each player's last 8 steady-state cards,
needing 5, are compared with the rest of the field's mean over the cards of the last 60
days. The standard error is the player's own standard deviation, floored at 1.5 strokes,
times the square root of 2 over their cards: the index is itself a mean of about as
many of their rounds, which doubles the variance. It warns at 1.5 strokes from the field
and 2 standard errors, and alerts at 3 strokes and 2.5 standard errors, in either
direction: an index too low, the par 3 error's effect on sirhcman (about +3.1 against
the field's +1), or too high. Eight rounds of luck limit it: on the synthetic field it
finds an index 6 strokes off every time and one 3.5 off about half the time, so A1 is
what catches a theme's error early, and B1 a player it leaves behind.

**B2. Outlier differentials.** A counted differential against the same player's others,
needing 5: *z = (D − mean) / sd*. Beyond 2.5 is listed. A day where 2 or more players
are 2.5 better than their others, at least 15% of the field, warns; 3 or more and 30%
alerts. The par 3 Friday of 2026-11-27 had −25.6 and −20.9.

**B3. Exceptional cuts.** Every cut, by day. A day where 2 or more steady-state players
took a cut warns, 3 or more alerts. A newcomer's cut is listed but not counted: a strong
newcomer playing well under the starting index takes one by design.

**B4. Caps.** A player whose index stands more than the soft cap over their low mark,
so the cap is holding them. Listed: the cap is meant to bind rarely, so each is a real
slump or an artifact to look into. While the caps are off (ADR 0038), the list shows
whom they would hold: the evidence for turning them on.

**B5. Big moves.** A steady-state round that moved its player's index by 2 or more
strokes. Listed. A newcomer's index moves that far by design.

**B6. Newcomers** (phase 4). Rounds 1 to 8: residual, finishing places, and whether they
came back.

### C. Handicaps and fairness

**C1. The stronger player's match share.** Over the steady-state matches of the last 28
days, the share of points (a halved match half) won by the player with the lower index.
The allowance targets 55% (design.md, The allowance). Matches on one day share a field,
so the standard error is from the spread of the daily shares, weighted by matches,
needing 5 days. It warns when the share's 2-standard-error interval falls outside 50%
to 60%, and alerts when the share itself is outside 40% to 70% and the interval does not
reach 50% to 60%. Each theme is shown, without a status.

**C2 to C4** (phase 4): points by index band; wins by band and each winner's round
against their own norm, the typical winner about 2 standard deviations better; each
day's handicap range and mean points.

### E. The model

**E1** (phase 4). The last estimate's report stored with the parameters: gamma on the
daily rounds and on every round, the mirrored-hole test, the skill-by-month test and
the variance components, beside the rounds since (task 39's count).

**E2** (phase 4). Before new parameters are adopted, a replay of the recent dailies under
them and under the current ones, compared on A1, B1 and C1.

## The pages

**`/admin/health`.** A card for each section: the pipeline (task 39's counts), course
ratings and slopes (A), indexes (B) and fairness (C), each with its status and open
flags, each flag linking to its day or player. Below it, a table of themes with each
one's A1 and A2 and their status, and its C1 share: the row that would have shown the
Friday error.

**`/admin/dailies/{day}/health`.** One competitive day. When a non-daily competition
exists it gets the same page, keyed by its seed.

- The header: theme, par, course rating, slope and field.
- A1 and A2 for the day, with a plot of adjusted gross against skill from elsewhere, the
  line the stored ratings give and the fitted line.
- The players: index, handicap, gross, adjusted gross, expected, residual, skill from
  elsewhere, differential and its z against the player's others, cut, index after and its
  move, points and place, each flag.
- The holes: par, rating, spread, field mean against expected, its z (A5).
- The day's matches: the stronger player's share; the winner's round against their
  others.

The dailies list links each day's page.

## Building it

- **The checks** are pure functions in `golf/ratings/health.py` over plain rows: each
  card's numbers, each match, each card's holes. They return each check's value,
  standard error, status and the rows behind it. The same module reads those rows from a
  site database, as `golf/ratings/sitedb.py` reads the fit's.
- **`golf-ratings health DB`** prints the report from a database copy, and
  `--day DAY` one day's.
- **`server/admin_health.py`** gathers the rows in one transaction and calls the checks;
  the routes are in `server/routes/admin_pages.py`. Computed on each page view: the
  competitive tables hold hundreds of cards. A stored daily snapshot waits until a trend
  or "what the page said on a past day" is wanted.
- **Thresholds** are one frozen dataclass of defaults in `golf/ratings/health.py`, so a
  change to one is a reviewed change.
- **The plot** is server-drawn inline SVG; admin pages hold their English directly.
- **Tests** run the checks on a synthetic field: players of known skill on a week of
  themes, their rounds drawn from the hole model's course-level form, the site's stored
  numbers computed from them. Under the true slopes nothing flags. With one theme's
  stored slopes too small, as the par 3 Fridays' were, A1 alerts for that theme and its
  outlier days flag (B2, B3); with one player's index held below their play, B1 flags
  them. No production data is checked in.

## Phases

| Phase | What | Task |
|-------|------|------|
| 1 | `golf/ratings/health.py` with A1, A2, B1 to B5 and C1, the synthetic field, `golf-ratings health` | 54 |
| 2 | The day's page, with A5 and the plot | 55 |
| 3 | `/admin/health` | 56 |
| 4 | A3, A4, A6, B6, C2 to C4, E1, E2; trends over time | 57 |

## Checked

These figures were taken with A1 and A2 on the raw gross (D120 in
[implementation_plan.md](implementation_plan.md) moved them to the adjusted gross) and
want checking again on a current copy.

On a copy of the production database of 2026-12-02 with migration 15's spreads reversed
and every step replayed under them (the state before the slope correction), the report
as of 2026-11-27, the second par 3 Friday, alerts on Casual Friday: slope ratio
1.51 ± 0.12. That day's page flags its two rounds far better than the players' others,
sirhcman's −25.6 and KillerApp23's −20.9. On the corrected database the theme reads
1.18 ± 0.10, healthy, and 2026-11-27 alone 1.04 ± 0.12. Both copies show Sunday Classic
playing about 4 strokes easier than rated and Ten-Club Thursday about 4 harder, each on
2 days.
