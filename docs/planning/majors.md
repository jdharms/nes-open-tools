# Gross Stroke Play and Majors: Development Plan

> **Note**: This document was written by Claude, from planning sessions with jdharms on
> 2026-12-07 and 2026-12-08. It is the plan for two additions to competitive play
> ([design.md](../competitive/design.md)): gross stroke play as a format of the daily,
> and majors, four-round events scored as 72-hole gross stroke play. Not built. The ADRs
> it needs are drafted below, under ADR drafts, and are not yet records.

## Goal

- **Gross stroke play** in every daily, beside net Stableford, net match play and skins:
  who shot the fewest strokes.
- **Majors**, a few times a year: four rounds open together for four days, scored as
  72-hole gross stroke play like a professional tour event, with a main event for
  players who stream their rounds, and a public leaderboard spectators can follow
  while the streams are live.

The daily draws 13 to 14 players a day as of 2026-12. The field the design was written
for was 3 to 6.

## Where this sits in the current design

- **Formats are pure functions** of a day's cards (`golf/ratings/formats.py`). Each
  day copies its formats into its `rules` JSON when it opens (`golf/ratings/rules.py`),
  so a new format applies only to days opened after it ships. `score_day` in
  `server/dailies.py` rebuilds a day's results whenever a card is filled, voided or
  restored.
- **A day's window is stored on its row.** `card_round` reads `opens_at` and `closes_at`
  from `dailies`, not from the 09:00 UTC rule, so a day with a longer window needs no
  change to how cards are written.
- **design.md, Formats** turned down "gross play of any kind as the main competition",
  by constraint 1 (skill levels compete). Gross stroke play in the daily is a side
  standing and never decides the day, so it stands with that. A major scored gross is a
  deliberate exception, for an occasional event rather than the everyday competition.
- **design.md, Integrity** turned down requiring a stream of the daily. A major's main
  event requires one, as a policy announced on Discord and not checked by the site.
- **design.md, Later** sketched short events with handicaps frozen at the start, and
  implementation task 32 with it. A gross major needs no handicaps, so this plan
  replaces that sketch.
- **ADR 0035** keeps the competition tables specific to the daily until a second kind
  of competition is designed. A major is that second kind. This plan builds it as a thin
  layer over four dailies rather than the general tables that ADR sketched (ADR draft C).

## Decisions

Agreed with jdharms on 2026-12-07 and 2026-12-08.

- **Gross stroke play is a format of every daily** opened after it ships. The net
  standing decides the day; low gross is its own result.
- **A major takes the place of the dailies on its four days.** Its rounds R1 to R4 are
  those four days' dailies, each open from the first day's 09:00 UTC until 10:00 UTC
  after the fourth day. Each round keeps a daily's results: net Stableford, matches,
  skins and gross stroke play.
- **A major is scored as 72-hole gross stroke play**, by total score to par over its
  rounds.
- **One event page over four seed pages.** The major's page holds the leaderboard and
  links each round to its own seed page, where the download stays.
- **The main event is for players who opt in**, on the major's page, before their first
  round of it is scanned. The streaming requirement is a policy jdharms announces on
  Discord; the site does not check streams, and has no "starting now" button.
- **There is no leaving the main event.** A player who stops simply does not play the
  remaining rounds, and is listed as incomplete.
- **A stream link is a separate opt-in.** An entrant may add a Twitch or YouTube link
  to show on the leaderboard, and change or remove it at any time. Publishing a link on
  the site is a different thing from sharing it in Discord, so it is never filled in
  from anywhere else.
- **Entrants' scores are public while the major is open.** The main event's
  leaderboard is shown to every visitor, signed in or not. A player who has not entered
  has not agreed to that, so their rounds follow the daily's spoiler rules until the
  major closes.

## Gross stroke play in the daily

- **The format.** `GROSS` in `golf/ratings/rules.py`, added to `DailyRules.formats`'
  default. `stroke_play(strokes, countback)` in `golf/ratings/formats.py` ranks players
  by total strokes, fewest first; ties are broken by countback, the fewest strokes over
  the last 9, 6, 3 and 1 holes in turn (`countback_key` with the sign turned), and
  players still tied share the position. `day_results` scores it when the day's rules
  list it.
- **Storage.** A migration adds `gross_position` to `daily_results`, NULL on days whose
  rules do not list the format. `score_day` fills it. A day opened before the release
  keeps the formats it stored and shows no gross standing; nothing is backfilled.
- **Winning.** Low gross is won in a field of at least `min_field`, like the day. The
  day's `won` stays the net standing's.
- **Pages.** `_daily_results.html` shows the gross standing beside the net one, under the
  same spoiler rule (`scores_hidden`). The home page's podium for the previous day stays
  net.
- **Records.** Low gross wins become a career count of their own when records (tasks 25
  and 26) are built.

## Majors

### Terms

| Term | Meaning |
|------|---------|
| Major | A four-round event set in the schedule, with its own name and page |
| Round | One of a major's four dailies, R1 to R4, each its own seed |
| Main event | The major's competition among its entrants: the one with a winner |
| Entrant | A player who opted in to the main event before their first round of the major |
| Field | Every player with a card on any of the major's rounds, entrants included |
| Thru | The number of the major's rounds a player has completed |
| Clubhouse lead | The best total among players who have completed every round |

### The schedule

Majors are declared in `golf/randomizer/data/daily_schedule.json`, in a third section
beside `weekdays` and `overrides`:

```json
"majors": {
  "2027-04-08": {
    "slug": "...",
    "theme": {"name": "...", "description": "..."},
    "course": "rotating_pins",
    "request": { ... }
  }
}
```

keyed by the first day. `golf/randomizer/daily.py` checks the file: a major's four days
may not overlap another major or a dated override, and `Schedule.plan(day)` for any of
them answers the major's round rather than the weekday's request. The theme is the
major's; each round's day stores it, as a daily stores its own.

### The window

- **Every round opens at 09:00 UTC on the first day and closes at 10:00 UTC the day after
  the fourth**: four days and the daily's grace hour.
- **A round's date is its nominal day**, the first day plus its round number less one,
  not the day it opens. This is the exception to ADR 0033's "a daily's date is the day
  it opens" (ADR draft B).
- **The rounds may be played in any order.** A round played out of order still gets its
  card and counts.
- **The grace hour after a major overlaps the next daily**, as any two dailies' do.

### Generation

- **The first day's rollover makes all four rounds.** `ensure_major` builds and stores
  the four seeds, the four `dailies` rows with the major's window and the major's own
  rows. The rollovers of the second to fourth days find their rows already stored, as
  `ensure_daily` does for a day it has made.
- **The PRNG seed** of each round is a keyed hash of the major's slug and the round
  number under the server secret, as a daily's is of its date.
- **Ratings.** The first day's run rates all four seeds. Rules are stored on all four
  days at once.
- **Courses.** Two modes, chosen per major in the schedule (see Open questions):
  - `four_seeds`: four seeds generated from the request, as four dailies would be.
  - `rotating_pins`: one layout played four times, as on tour. R1 is generated from the
    request. R2 to R4 reuse R1's manifest with new hole seeds, which also redraw the
    wind: each hole's wind seed fixes its pin ([manifest.md](../manifest.md),
    Wind), so a search over candidate hole seeds finds, for each hole, one that gives
    a pin the hole has not used in an earlier round. Each round is still its own seed,
    with its own ratings, ROM, QR codes and magic words. It needs every hole to have
    four distinct pins. On 2026-12-08 all 155 live catalog holes do (144 vanilla, 11
    community; no derived holes exist yet), but nothing checks it when a hole is
    published.
- **Not in this plan**: one ROM holding all four rounds through `tournament_days`
  ([tournament_days.md](../tournament_days.md)). Its rounds carry no day in their QR
  code and it does not stack with `round_stats`; it is meant for downloads with no QR
  code.
- **Magic words** name the major and the round rather than a date, since a round is
  playable on days other than its own. The words are jdharms's to choose, and need
  checking on screen as the three-letter daily words were. A rerun's words follow the
  daily's pattern and end in `RERUN`.

### Storage

`server/majors.py` is the only code that writes these tables. The four rounds' own rows
stay in the daily's tables, written by `server/dailies.py` as now.

| Table | Holds |
|-------|-------|
| `majors` | `slug` (primary key), the theme as it was read, the request, the course mode, `first_day`, `opens_at`, `closes_at`, created_at, withdrawn_at, and `rules` as JSON: the scoring, the tie rule and the countback |
| `major_rounds` | major, round number 1 to 4, `day` (unique; a `dailies.day`) |
| `major_entries` | major, user (primary key together), `entered_at`, and `stream_url`, NULL when none |
| `major_results` | major, user: rounds completed, strokes, score to par, position (the live order while open; NULL at close for a player who did not complete every round), whether an entrant, whether they won the main event |

- **An entry is refused** once the player has a card on any of the major's days,
  whether or not its round is still recorded. Entering needs a signed-in player and an
  open major. Nothing deletes an entry.
- **A stream link** is stored only as an `https://` URL whose host is `twitch.tv`,
  `www.twitch.tv`, `m.twitch.tv`, `youtube.com`, `www.youtube.com`, `m.youtube.com` or
  `youtu.be`. Removing it sets the column to NULL; nothing else keeps a copy.
- **What is fixed when.** The major's rules are stored when it is made, as a daily's
  are. Its results are rebuilt from its rounds' cards, like a day's.

### Scoring

`score_major` in `golf/ratings/formats.py` is a pure function of the major's rounds'
cards whose rounds are recorded, each round's par, the entrants and the rules.
`server/majors.py` runs it wherever `score_day` runs for one of the major's days: a
card filled, a round voided or restored, a round's day withdrawn or restored.

- **A player's score is to par**, summed over the rounds they have completed. Each
  round's par is its seed's; under natural par the four may differ.
- **While the major is open**, players are ordered by score to par, then by rounds
  completed, most first; equal players share a position (shown as T3).
- **The clubhouse lead** is the best total of the players who have completed every
  round, and is shown once one has.
- **At close**, only players who completed every round take a position; the rest are
  listed as incomplete, by rounds completed and then score. The main event's winner is
  the entrant in first. A tie for first follows the major's tie rule (Open questions).
- **The main event and the field are ranked the same way**: the main event over
  entrants only, the field over everyone.
- **A withdrawn round** drops out, and the major is scored over the others, as a
  shortened tour event is. A withdrawn major has no results.
- **Indexes.** Every round is a daily, so its cards count toward indexes as a daily's
  do (ADR 0034, ADR 0035). A player who plays all four rounds on the first day has their
  index move four times.

### What each viewer sees

| | While open | After close |
|---|---|---|
| Main event leaderboard: entrants, their round scores, totals and stream links | Everyone | Everyone |
| An entrant's hole-by-hole scores | Collapsed for a viewer who has not played that round, as on a closed daily | Same |
| The field's leaderboard, and every player's net results on a round (Stableford, matches, skins) | A viewer who has played the round, as a daily's (`scores_hidden`) | Everyone, cards collapsed as on any closed daily |
| Link preview cards | No scores, as on every page | Same |

`scores_hidden` gains the major's case: a round's results are hidden from a viewer who
has not played it, except the entrants' totals, while the major is open.

### Pages

- **`/major/<slug>`**: the name and description, the dates and a countdown to close, the
  four rounds, each with its seed's par, course rating and distance and a link to its
  seed page, the signed-in player's own rounds (R1 74 (+2), R2 not played, ...), the
  opt-in to the main event before their first round, the stream link field for an
  entrant, and the leaderboards: the main event's, and the field's when the viewer may
  see it. Columns: position, player and stream link, score to par, thru, R1 to R4 and
  total strokes.
- **A round's seed page** says it is round N of the major and links to its page. The
  download, the yardage book and its own results stay where they are.
- **`/daily`** redirects to the major's page while a major is open. `daily_seed` and
  `previous_daily` in `server/dailies.py` learn that a major's days are one event: the
  Daily Seed panel on the home page shows the major while it is open, and the previous
  daily, after it closes, shows the major's final main event standing.
- **The calendar** shows a major's four days as one entry linking to its page.
- **Admin.** `/admin/dailies` lists a major's rounds under it, with withdrawing a round
  (the existing day withdrawal, which rescores the major) and withdrawing the whole
  major, both through `server/audit.py`.
- Player-facing text uses string keys with empty text (Not Claude's to write).

## ADR drafts

Not yet records. Each would be created with `golf-adr`, `proposed`, `--drafted-by
Claude`, when the work starts.

### A: Gross stroke play is scored beside the net formats and never decides the day

- **Context.** The daily scores net Stableford, net match play and skins.
  design.md turned down gross play as the main competition by constraint 1. The field
  has grown to 13 or 14 a day, and players want to know who shot the lowest.
- **Decision.** Every daily opened from the release scores gross stroke play as a
  fourth format: a standing by total strokes, ties broken by countback on the fewest
  strokes over the last 9, 6, 3 and 1 holes, still tied shared. Low gross is won in a
  field of at least the day's minimum, and is a career count of its own. The net
  standing decides the day, and only it is on the home page's podium.
- **Rejected.** Gross as the day's result: the strongest player would win nearly every
  day, against constraint 1. Backfilling gross results on past days: a day keeps the
  formats it opened with.
- **Consequences.** A migration to `daily_results`. Records count low gross apart from
  daily wins.
- **Revisit when** players treat low gross as the day's real result, or the field
  splits into players who play only for one or the other.

### B: A major is four dailies played as one event, open together for four days and scored as 72-hole gross stroke play

- **Context.** Players want an occasional event like a tour major. ADR 0033 makes the
  daily one seed a day, open 25 hours and named by its date. design.md sketched short
  events with frozen handicaps.
- **Decision.** A major is set in the schedule by its first day. Its rounds are the
  dailies of its four days, each its own seed, all open from 09:00 UTC on the first day
  to 10:00 UTC after the fourth, playable in any order. A round's date is its nominal
  day; its magic words name the major and the round. Each round keeps a daily's
  results. The major is scored as 72-hole gross stroke play by total to par; only
  players who complete every round take a position at close. A withdrawn round drops
  out of the scoring. Rounds count toward indexes as dailies. This is an exception to
  ADR 0033's window and naming for a major's days, and leaves every other day as it was.
- **Rejected.**
  - A major beside the dailies: players would have two seeds a day, and the major is
    the event those days.
  - Rounds released one a day, as a tour plays them: players who miss a day would miss
    a round.
  - Rounds in order: a round played out of order would have no card.
  - Net scoring with frozen handicaps (design.md, Later): a major is the place for
    golf's own result, gross, and each round's net results remain.
  - One ROM with four days (`tournament_days`): its QR code carries no day.
  - One page holding all four downloads: the download form, its entry and keys, the
    yardage book and a seed's withdrawn and spoiler states are built per seed.
- **Consequences.** `daily_seed`, `previous_daily`, the rollover and the calendar learn
  about majors. A player who plays last can know the score to beat, as on tour.
- **Revisit when** majors draw a field the dailies do not, or players ask for rounds in
  order.

### C: A major's main event is opt-in, its streams a policy off the site, and its leaderboard public while it is open

- **Context.** jdharms requires main event players to stream their rounds on Twitch or
  YouTube, and the major is a spectator event. design.md, Integrity turned down
  requiring a stream of the daily. Daily scores are hidden from a viewer who has not
  played until the day closes. ADR 0035 deferred general competition tables to the
  second kind of competition.
- **Decision.** A player enters the main event on the major's page before their first
  round of it is scanned, and cannot leave it; a player who stops does not play the
  remaining rounds. The streaming requirement is announced on Discord and not checked by
  the site. An entrant may publish a Twitch or YouTube link on the leaderboard, and
  remove it at any time. Entrants' scores are public while the major is open, their
  hole-by-hole scores collapsed for a viewer who has not played that round; every other
  player's follow the daily's rules until close. The major is stored in its own tables
  over the daily's, not in general competition tables.
- **Rejected.**
  - Site machinery to check streams, or a "starting now" button: jdharms knows the
    players and enforces the policy on Discord.
  - An admin list of entrants: opt-in is the player's own act.
  - Leaving the main event: not playing serves.
  - Publishing everyone's scores while the major is open: players who have not entered
    have not agreed to be public competitors.
  - Stream links copied from Discord: publishing on the site is a separate consent.
  - General competition tables (ADR 0035's sketch): a major's rounds are already dailies,
    so a thin layer serves; games players arrange are still undesigned.
- **Consequences.** The site stores a stream link only when a player gives it. The
  stream requirement applies only to majors' main events; the daily's rule against
  requiring streams stands.
- **Revisit when** the field outgrows jdharms knowing every player, a stream link is
  abused, or a game players arrange is designed.

## Open questions

| Question | Leaning |
|----------|---------|
| Course mode: four seeds or one layout with rotating pins | Rotating pins: every live catalog hole has four distinct pins (2026-12-08) |
| A tie for first in the main event | Countback over R4, then its last 9, 6, 3 and 1 holes; shared if still tied. Other places shared |
| A net 72-hole leaderboard beside the gross one, summing each round's Stableford points | Worth it: nearly free from the round cards, and a race for the rest of the field |
| Whether an admin can remove an entrant who broke the streaming policy | Leave out until needed; the leaderboard can note it by hand in Discord |
| Entering before the major opens | No: entries open with the major |
| Majors in records: wins, top tens | With records (tasks 25 and 26) |
| A Discord post when a major closes | With the daily's close announcement (design.md, Architecture) |

## Development plan

Each item is about one pull request and ends with tests passing.

1. **Gross stroke play.** `GROSS` and `stroke_play` with unit tests (ties, countback,
   a field of one); the migration adding `gross_position`; `score_day`,
   `load_day_results` and `_daily_results.html`; string keys. Server tests: a day opened
   with the format shows it, one opened before does not, a void rescores it, and it is
   hidden from a viewer who has not played. ADR A.
2. **Decisions on the open questions** that block building: course mode, the tie rule.
   ADRs B and C created as proposed.
3. **The schedule.** The `majors` section in `daily_schedule.json` and its checks in
   `golf/randomizer/daily.py`: overlap with overrides and other majors, `plan` for a
   major's day, the round PRNG seed and magic words. Unit tests for each refusal.
4. **Rotating pins**, if chosen: generating R2 to R4 from R1's manifest with a pin per
   hole not used before, in `golf/randomizer/`. Tests that every hole's four pins are
   distinct across the four seeds and that the search is deterministic from the seed.
   `hole_check` (`golf/formats/hole_check.py`) gains a check that a hole's four pins
   are distinct, which `golf-derive` already runs (`golf/randomizer/derive.py`);
   `golf-community` runs no `hole_check` today, so its publish gains the same check.
5. **Storage and generation.** The migration for the four tables; `server/majors.py`
   with `ensure_major` at the first day's rollover, entries and stream links;
   `daily_seed` and `previous_daily` for a major's days. Database tests: the four rows
   and windows, a later day's rollover generating nothing, an entry refused after a card
   and on a closed major, stream link validation and removal, and audit rows.
6. **Scoring.** `score_major` with unit tests (to par across different pars, thru
   ordering, the clubhouse lead, incomplete at close, a withdrawn round, the tie rule);
   the rescore hooks beside `score_day`'s; `scores_hidden` for majors.
7. **Pages.** `server/routes/major_pages.py` with `/major/<slug>`; the seed page's
   banner; `/daily`, the home page and the calendar; string keys. Tests for what each
   viewer sees (the table above), signed out, signed in without a round, an entrant and a
   field player. `server/dev_fixtures.py` gains a major in progress, and the pages are
   captured with `golf-site-screenshot` at desktop width.
8. **Admin.** A major's rounds on `/admin/dailies`, withdrawing a round and the major.
9. **Docs.** design.md (Formats, On the site, Integrity, Later),
   [data_model.md](../competitive/data_model.md) (Results and a Majors section),
   [schedule.md](../competitive/schedule.md) (majors in the schedule),
   [implementation_plan.md](../competitive/implementation_plan.md) (task 32 replaced by
   this plan), `server/CLAUDE.md` (`server/majors.py` and its tables, the routes list),
   `docs/randomizer_devplan.md` (data model and routes), and this plan marked built.

## Not Claude's to write

- Every new string's text: the gross standing, the major's page, the opt-in and the
  stream link field.
- The streaming policy and how it is announced.
- Each major's name, description and magic words.
