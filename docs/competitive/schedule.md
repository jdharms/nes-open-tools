# Competitive play: the weekly schedule

> **Note**: This document was written by Claude, from design sessions with jdharms on
> 2026-11-12, 2026-11-16, 2026-12-08, 2026-12-17
> and 2026-12-23. It holds each weekday's feel and the reasons for its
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
| Monday | Easy | Natural par, no expert holes, gentle wind; US ROM only one week in four, community holes the other three |
| Tuesday | Easy to medium | Standard, one expert hole a nine, vanilla wind or vanilla with no strong holes |
| Wednesday | Medium | Standard, one expert hole a nine, strong wind |
| Thursday | Hard | Standard, one expert hole a nine, every hazard water, a wind that turns strong partway (back-nine pressure, a storm rolling in or one passing), with a direction profile (veering, backing or out and back) |
| Friday | Casual Friday | Par 3s, derived holes included, any speed profile but `strong`, any direction profile |
| Saturday | Hardest | Natural par, two expert holes a nine, vanilla wind with no gentle holes, a storm (rolling in or passing), a dying wind or back-nine pressure, from vanilla directions or turning round the compass |
| Sunday | Sunday Classic | A vanilla US ROM course with a storm, from vanilla directions or turning round the compass; mirrored whole or not at all. US ROM only |

Every day but Sunday has a 50% mirror chance and a 50% hazard chance, save Thursday's
100% with every hazard water (`water_chance`, ADR 0053), and draws community holes beside
both ROMs' (ADR 0049), except Monday's US-only week.

Rated under the 2026-12-17 ratings run, 400 simulated seeds a weekday, the days come to
these course ratings over par (for an index-0 player; the field plays about 4 to 5
strokes better), with the community holes each draws. Thursday's figures are
from its earlier request, a 10-club bag with ordinary hazards and `tailwind_out` among its
winds, and have not been measured for the current one. A hole with a hazard redraw is
rated without its terrain and pin terms, as a build the site has not seen.

| Day | Mean | sd | 10th to 90th percentile | Strokes from wind | Community holes a course | Courses with none |
|-----|------|----|-------------------------|-------------------|--------------------------|-------------------|
| Monday | +4.7 | 2.3 | +1.2 to +7.5 | +0.8 | 1.2 | 33% |
| Tuesday | +8.3 | 1.9 | +5.7 to +10.7 | +2.5 | 1.6 | 15% |
| Wednesday | +10.2 | 1.9 | +7.7 to +12.8 | +4.3 | 1.7 | 15% |
| Thursday | +8.8 | 2.0 | +6.0 to +11.6 | +3.0 | 1.7 | 13% |
| Friday | +4.9 | 1.6 | +2.7 to +7.1 | +2.5 | 4.3 | 0% |
| Saturday | +10.3 | 2.2 | +7.3 to +13.2 | +2.7 | 1.3 | 23% |
| Sunday | +2.6 | 1.2 | +1.1 to +4.2 | +2.5 | 0 | 100% |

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
- **Community holes, every day but Sunday** (ADR 0049). Sunday's vanilla course has no
  slot for them. With 11 in the catalog they move no day's rating by more than a third of
  a stroke, save Monday's US-only week: there they are a large share of a small pool and
  rate harder than the NES Open holes they displace, taking the week from +1.2 to +2.2,
  so that week stays NES Open alone. Friday's par 3s take the most, over four a course,
  and rate slightly easier than the vanilla ones. No day asks for new holes
  (`new_min`): rolling holes off could leave a weekday's request one the pool cannot
  meet.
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
- **Only Wednesday has strong wind on all 18 holes** (jdharms, 2026-12-26). In the week of
  2026-12-23 Friday and Saturday both drew `strong` too, and three such courses in four
  days noticeably fatigued players. It is also Wednesday's own flavor, which other days
  having it lessens. Leaving it out barely moves Friday's rating.
- **Thirsty Thursday** (jdharms, 2026-12-23). Every bunker is water. It takes the place of
  Ten-Club Thursday, a bag of at most 10 clubs, which the community had tired of, and is
  on trial.
- **Thursday's wind turns strong partway**, which sets it apart from Wednesday's steady
  wind: back-nine pressure and a storm rolling in stay strong to the finish, and a storm
  passing, added for variety, dies before it. `tailwind_out` is left out, since it turns
  the back nine into a headwind just as the wind picks up, too much with water everywhere;
  `out_and_back` still comes out that way now and then. `veering` and `backing` are there
  rather than `prevailing`: they rate the same, but a prevailing wind puts the whole round
  into one cone, mostly into the wind or mostly behind it, and its rounds spread about
  twice as widely in strokes from wind as a turning wind's.
- **Thursday's rating does not know about the water.** Ratings key a hole's terrain by the
  hole as built, so its all-water version is one terrain that comes up again on later
  Thursdays (two, counting its mirror), and gathers rounds as an ordinary shuffle does
  not. The terrain term is shrunk hard, so until many rounds are in a wet hole rates close
  to its layout, probably too easy, and what the fit does learn goes mostly to the
  layout, which the hole's other versions share. The ratings health page's Thursday
  figures say whether that matters.
- **Saturday and Sunday may turn round the compass.** `veering` and `backing` rate as
  vanilla directions do, so they add a twist without changing either day's difficulty.
- **Saturday's wind varies** (jdharms, 2026-12-26): `no_gentle`, or one of the four storm
  profiles. They rate about 1.6 strokes calmer than `strong`, which leaves Saturday level
  with Wednesday; its second expert hole a nine is what keeps it there.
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
