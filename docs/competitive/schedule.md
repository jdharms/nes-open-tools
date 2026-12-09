# Competitive play: the weekly schedule

> **Note**: This document was written by Claude, from design sessions with jdharms on
> 2026-11-12, 2026-11-16 and 2026-12-08. It holds each weekday's feel and the reasons for its
> settings. How the schedule works, and what it may not do, is in
> [design.md](design.md) (The week) and ADR 0033.

The settings themselves are the requests in `golf/randomizer/data/daily_schedule.json`,
one per weekday and one per dated override, each with the theme that names the day on
the site: a name and an optional one-line description, stored with the day when it is
made. That file is the schedule; a change to it is tuned there and recorded in git
history, and `golf/randomizer/daily.py` checks it.

## The week

Difficulty rises from Monday to Saturday, after the New York Times crossword. Friday and
Sunday step outside the arc.

| Day | Feel | What sets it apart |
|-----|------|--------------------|
| Monday | Easy | Natural par, no expert holes, gentle wind; US ROM only one week in four |
| Tuesday | Easy to medium | Standard, one expert hole a nine, vanilla wind or vanilla with no strong holes |
| Wednesday | Medium | Standard, one expert hole a nine, strong wind |
| Thursday | Hard | Standard, one expert hole a nine, a wind that builds to a strong finish (back-nine pressure or a storm rolling in), with a direction profile (veering, backing, out and back or tailwind out), a bag of at most 10 clubs |
| Friday | Casual Friday | Par 3s, derived holes included, any wind: every speed and direction profile |
| Saturday | Hardest | Natural par, two expert holes a nine, strong wind, from vanilla directions or turning round the compass |
| Sunday | Sunday Classic | A vanilla US ROM course with a storm, from vanilla directions or turning round the compass; mirrored whole or not at all. US ROM only |

Every day but Sunday has a 50% mirror chance and a 50% hazard chance. Thursday's
`tailwind_out` puts the back nine into a headwind, which makes `back_nine_pressure`
fiercer, and so does a storm rolling in.

Rated under the 2026-12-08 ratings run, 400 simulated seeds a weekday, the days come to
these course ratings over par (for an index-0 player; the field plays about 4 to 5
strokes better). The 10-club bag is not in Thursday's figure, since the hole model fits
only full-bag rounds.

| Day | Mean | sd | 10th to 90th percentile | Strokes from wind |
|-----|------|----|-------------------------|-------------------|
| Monday | +4.5 | 2.4 | +0.8 to +7.4 | +0.8 |
| Tuesday | +8.0 | 1.9 | +5.7 to +10.7 | +2.3 |
| Wednesday | +9.7 | 2.0 | +7.2 to +12.4 | +4.0 |
| Thursday | +8.6 | 2.2 | +5.8 to +11.5 | +2.7 |
| Friday | +5.3 | 1.5 | +3.3 to +7.1 | +2.6 |
| Saturday | +11.2 | 2.1 | +8.6 to +13.9 | +4.1 |
| Sunday | +2.5 | 1.1 | +1.1 to +3.8 | +2.5 |

## Why

- **Mainstream days.** Standard is the mode players share: since course modes shipped, a
  standard seed has drawn 3.3 rounds, 12 players in all, against 1.7 rounds and 5 players
  for a par 3 seed, most of those from one player. Regulars who have never played a par 3
  or executive course would sit out a day of one, so five of seven days are standard or
  natural par.
- **Saturday is hardest**, as the crossword's is: the arc is prescriptive, not fitted to
  when players play. The field is too small for its busiest day to be stable. Friday's
  par 3 course is short, for a Friday evening.
- **Sunday is special.** The original course is familiar, so the twists are what a
  player notices. It is the one day that always needs only the US ROM, the entry point for a
  player without Mario Open. Its holes have the most rounds behind them, so its course
  rating should be the steadiest of the week. If it grows stale it can become one set of
  a rotating Sunday theme: the classic remix, an executive course, a limited bag, a hard
  storm course.
- **Every other day uses both ROMs.** 91 of the 105 seeds on the site need the JP ROM,
  and 13 of the 14 players who have posted a round have played one. Monday is the one
  exception, US holes only one week in four: Mario Open's holes play harder than NES
  Open's even without the expert ones, and US holes alone take about 4 strokes off a
  Monday's rating.
- **Monday's wind is gentle.** Vanilla wind rates barely calmer than moderate; gentle
  takes about a stroke off.
- **Tuesday's wind is vanilla or `no_strong`.** `no_strong` rates about half a stroke
  calmer than vanilla, where moderate rated about half a stroke harder, so Tuesday sits
  below Thursday and narrows the step up from Monday. That step, about 4 strokes, comes
  from the course rules, not the wind: Monday's natural par without expert holes against
  Tuesday's standard course with one a nine. Raising Monday's wind to `gentle` or
  `no_strong` would have closed the step as much; jdharms chose to lower Tuesday.
- **Wednesday is strong wind all round.** Every storm profile rates calmer than
  Tuesday's vanilla or moderate wind, since a storm covers only part of the round.
- **Thursday's wind builds to a strong finish**, which sets it apart from Wednesday's
  steady wind. Its wind rates about as hard as Tuesday's; the 10-club bag, which leaves
  gaps a player has to play around, is what makes it harder, and the ratings do not
  measure it. A storm that dies or passes is left out: against `tailwind_out` it dies
  before the back nine turns into the wind. The two wind fields are drawn independently,
  so `back_nine_pressure` meets `tailwind_out` only some weeks. `veering` and `backing`
  take the place `prevailing` had: they rate the same, but a prevailing wind puts the
  whole round into one cone, mostly into the wind or mostly behind it, and its rounds
  spread about twice as widely in strokes from wind as a turning wind's.
- **Saturday and Sunday may turn round the compass.** `veering` and `backing` rate as
  vanilla directions do, so they add a twist without changing either day's difficulty.
- **Saturday caps expert holes at two a nine.** With no cap a Saturday rated about 1.3
  strokes harder and its hardest tenth about 1.7, beyond what the arc needs.

## Fairness

The arc matters less to fairness than it looks: slope already scales the strokes a
player receives. It is there for flavor and for gross scores. It has a cost to watch:
Friday is where a slope error is likeliest, since a slope too small turns a strong
player's good par 3 round into an inflated differential. The first two Fridays did that,
until gamma was fitted on the daily rounds and their slopes corrected from about 0.6 to
about 0.77 (ADR 0037). A player who plays only Fridays has an index built from par 3
courses alone. The backtest (task 9) should replay a weekly schedule.

The levers the site's rounds show to move difficulty are the expert cap and wind
strength: strong wind comes out about 2 strokes harder than a player's norm, and no
expert cap about 1.5. Mirror and hazard chances and the ROMs used show nothing beyond
noise, and every effect is confounded with players improving over time. The arc is tuned
once seeds can be rated.
