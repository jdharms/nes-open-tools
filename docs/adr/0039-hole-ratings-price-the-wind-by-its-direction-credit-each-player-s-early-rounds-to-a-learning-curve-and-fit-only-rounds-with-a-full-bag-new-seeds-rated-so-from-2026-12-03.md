+++
status = "accepted"
date = 2026-12-03
area = "site"
permanent = false
revisit_when = "practice rounds played alongside the dailies show a daily-round gap within players again, a held-out check stops favoring learning curves over one skill, or a seed's club rules come to be rated rather than left out"
drafted_by = "Claude"
supersedes = []
+++

# Hole ratings price the wind by its direction, credit each player's early rounds to a learning curve, and fit only rounds with a full bag, new seeds rated so from 2026-12-03

## Context

ADR 0034's hole model had one wind term, linear in the speed anchor whatever the
direction, and one skill per player for all time; it fitted every slot-0 round. By
2026-12-03 the site held 538 rounds from 21 players, 201 of them dailies, and held-out
checks (whole seeds rated from the rest) found three things wrong:

- **Wind direction.** Under the one term, held-out holes ran 0.22 strokes worse than
  expected into a headwind and 0.22 better with a tailwind. A headwind costs about twice
  what a tailwind gives back.
- **Players improve.** Held-out practice rounds ran +3.6 strokes against expectation in
  September, +1.9 in October and about 0 in November, and dailies -2.9: the one skill
  averaged each player over weeks in which most of them got better. The site's players
  joined at different points of the game, from NES Open experts to first-timers, so the
  improvement is neither one shared curve nor one calendar. Since players played the
  NES Open holes earlier in their careers than the rest, the reference holes looked
  harder than they are, and every other hole about a stroke a round easier.
- **Club rules.** About one round in eleven was played on a seed that limits the bag,
  down to two clubs, which the model reads as the holes being harder.

A daily-round term, for players trying harder on the daily, was the first explanation
of the daily rounds' gap. It was mostly the improvement above, since 285 of the 337
practice rounds came before the first daily, and partly the club-restricted rounds.

## Decision

**Wind is priced by direction** (design.md, Rating holes and courses). Two fixed terms:
`wind` strokes a hole per unit of the speed anchor, and `headwind` per unit of speed
times the cosine of the wind's angle from a pure headwind, from `seed_holes.wind_direction`.
On the 2026-12-03 database they are +0.025 and +0.031.

**Each player's skill follows a learning curve** (design.md, Fitting). Their skill on a
round is their skill now plus their learning rate times how far behind their latest
round it was, `log(1 + rounds before their latest) - log(1 + rounds before this one)`.
The field's rate is unpenalized and each player's is a random effect around it (the
`learning` group, replacing the month group), so a player's fitted skill is their skill
at their latest round. On the 2026-12-03 database the field's rate is +0.185 strokes a
hole per unit, and players' vary about it by 0.155.

**Only rounds on a seed with a full bag are fitted.** A round whose seed's club rules are
not `ClubRules()` is read, and counts toward its player's rounds for their curve, but
gives the fit no hole scores. Ten-Club Thursday's rounds are among them; whether a
seed's rating should account for its club rules is a question apart.

**The parameters are re-estimated under the new model, with gamma kept at 0.26.** EM
gives 0.297 on the daily rounds (90% of 100 resampled rosters between 0.21 and 0.41);
keeping 0.26 leaves new seeds' slopes on the footing of every stored seed's until the
next re-estimate.

**Forward only.** The model version is 2. From the first refit after the deploy, new
seeds are rated by the new model; stored seeds keep their ratings, as ADR 0034 has them.
A version 1 run, without a headwind coefficient, rates as if it were 0, so a deploy
before that refit rates new seeds as before.

## Rejected alternatives

- **Separate head, tail and crosswind terms.** They fit no better than the cosine, with
  one more number.
- **Mapping the rounds before `wind_fix` (build 6) to the bearing played.** Eight of
  sixteen directions blew elsewhere than stored, but mapping them changed no
  coefficient and no prediction measurably; dropping them lost information on their
  holes. They are fitted as stored, with no mapping to keep.
- **A skill per player per month**, the month group: months cut across when players'
  play changed, and a month's few rounds say little.
- **A skill that drifts round by round.** Held out, it gained a quarter of what learning
  curves gain: each player's path rested on their own noisy rounds alone.
- **One learning curve for every player, or levels by calendar week.** The two could not
  be told apart, and neither fitted better than a curve per player; a pro and a
  first-timer joining the same week learn nothing alike.
- **A fixed term for daily rounds** (about -5 strokes a round alone). With learning
  curves and only full-bag rounds it predicts held-out seeds no better, and within each
  player dailies and the practice rounds played since they began differ by -0.7 +/- 1.1
  strokes a round. Players may try harder on the daily; it is not yet measurable.
- **Gamma 0.30.** What the estimate says, but inside its own uncertainty and short of
  ADR 0037's revisit point; the month-end change of reference brings a re-estimate.
- **Re-rating every stored seed under the new model, replaying indexes and keeping
  results shown.** Everything would sit on the new level at once, but every index would
  move at once, and the change of reference planned for the end of December 2026
  (implementation plan, tasks 41 to 46) converts stored ratings anyway; two conversions
  in a month were not worth sparing the changeover below.

## Consequences

- **New seeds rate about 1 to 2 strokes higher than the old model gave them**, a change
  of level, not of seeds against each other: the learning curves make the reference
  holes easier against the rest. Across stored seeds the new model is +0.94 on average
  against the old fitted today, and about +1.5 to +2.5 on recent dailies.
- **The changeover.** Until a player's last 10 rounds are on seeds rated by the new
  model, their index is on the old level against new course ratings, so their handicaps
  run about 1 to 2 strokes high. That is about equal for regulars, so matches and
  standings between them barely change; a player who plays rarely carries the old level
  longer. Indexes settle about that much lower over about 10 dailies, and in the
  meantime a good round clears an exceptional score reduction more easily.
- **Seeds whose wind blows mostly one way move by a stroke or more** against seeds of
  mixed wind: the change that reorders seeds.
- **A player's fitted index is their current one**, not their average since joining.
  `golf-ratings fit` and the backtest read it so.
- **Restricted seeds are rated as if every player carried a full bag**, as before; their
  rounds no longer distort the holes they share with other seeds.
- **`golf-ratings estimate` reports the learning curves** where it reported the month
  group: how far live seeds' course ratings move against one skill for all time.

## Sources

- Analysis of the production database of 2026-12-02 and 12-03 with jdharms (session
  9e833942): wind terms by direction against held-out seeds, the daily-round gap against
  time, experience and club rules, drifting skill and learning curves compared held out,
  the rounds before `wind_fix` stored, mapped and dropped, and stored seeds' ratings
  against the old and new models.
- `docs/competitive/design.md` (Rating holes and courses, Fitting),
  `docs/competitive/implementation_plan.md` (D108 to D113), `docs/competitive/data_model.md`
  (Ratings runs) and ADRs 0034 and 0037.
- The code: `golf/ratings/model.py` (`fixed_matrix`, `behind`, the `learning` group),
  `golf/ratings/sitedb.py` (`full_bag`, `round_observations`), `golf/ratings/estimate.py`,
  `server/ratings.py` (`refit`) and `golf/ratings/run.py` (`MODEL_VERSION`).
