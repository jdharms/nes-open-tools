# Competitive play: rating corrections

> **Note**: This document was written by Claude, from a discussion with jdharms on
> 2026-12-03, after the par 3 slope error (ADR 0037) and the ratings health pages
> ([ratings_health.md](ratings_health.md)). It is a plan, not built: the design and
> implementation of an operation that corrects stored seed ratings when they are found
> wrong, and when to reach for it. Kept ready for the day it is needed.

A seed's ratings are written once and never redone (ADR 0034). When a whole kind of
course is rated wrong, as the par 3 Fridays' slopes were, every round on those seeds has
fed players' indexes a wrong differential. ADR 0037 corrected that once, by a migration
and code written for the occasion. This operation is that correction made general and
routine: pick the seeds, say how their ratings were wrong, preview what changes, apply
it in one transaction, and undo it if needed.

## When to reach for it

A rating error is found by the health pages: A1 (realized slope) or A2 (realized course
rating) alerting on a theme, a day's page flagging a day, or B2 and B3 flagging rounds far
better than players' others. Then:

1. **Is it recurring?** A theme or kind of course that will be rated wrong again needs a
   **forward fix** first: the model or its parameters, as ADR 0037 changed gamma. This
   operation only corrects seeds already stored; without a forward fix, the next seed is
   rated wrong again.
2. **Is it one-off and small?** With the caps above the low mark off (ADR 0038), an error
   leaves an index once the rounds it touched leave the player's best 8 of 10: about 10
   rounds. **Doing nothing** is a real option.
3. **Is it recurring, a slope error, or large?** **Correct it.** A slope error treats
   players unequally by skill, so it shifts net results between them; a course rating
   error shifts everyone who played the day alike. A recurring error never fades by
   itself, since each week adds new rounds.
4. **Is there no correct rating at all?** A seed broken by a bug, an unplayable hole, an
   outage, a day under investigation. **Excluding** the day from indexes while keeping
   its results fits that, and this operation does not. Exclusion is not built (see
   [Exclusion](#exclusion)).

### Why correct rather than exclude

On the production database of 2026-12-03, the 14 players with 3 or more rounds who
played a par 3 Friday, replayed three ways under the index rules: the uncorrected slopes
(the error as it happened), the uncorrected slopes with both Fridays left out of
indexes, and the corrected slopes. Each column is how far an index is from the corrected
one, in strokes:

| As of | Error left in: mean, median, max | Fridays excluded: mean, median, max |
|---|---|---|
| 2026-11-27, the second par 3 Friday | 0.42, 0.14, 3.14 | 0.86, 0.68, 1.94 |
| 2026-12-01, before the correction | 0.39, 0.19, 1.09 | 0.80, 0.86, 1.38 |

The error was large for one player and small for the rest. Exclusion halved the large
one and moved nearly everyone most of a stroke: with records of 8 to 15 rounds, each round
is about a tenth of an index, and a correctly rated par 3 round says as much about a
player as any other. A correction keeps the information and fixes its scale.

## What it does

### 1. The seeds

Filters over what the site stores, combined with AND; at least one is required, and the
resolved list is always shown before anything is written:

| Filter | Selects |
|---|---|
| `--seed ID ...` | these seeds |
| `--day DAY ...`, `--from DAY`, `--to DAY` | the seeds of these dailies (each day's current seed) |
| `--theme NAME` | the dailies of a theme, by its stored name |
| `--par N` | seeds of this par |
| `--course NAME` | seeds that are this vanilla course (`nes_us`, `nes_uk`, `nes_japan`, ...), mirrored or not |

Only rated seeds are selected. Seeds that were no daily may be included: their ratings
show on their seed pages, but only daily rounds count toward an index.

A theme filter and a course filter answer different questions. Sunday Classic's first two
days were both the Japan course; a correction by theme assumes the error is Sunday's, by
course that it is the course's. Decide which the evidence supports before choosing.

### 2. The change

Two kinds, and only these, because both keep every hole's stroke index: the stroke
indexes are written into every ROM downloaded for the seed (ADR 0036), so they never
change.

| Kind | Effect on each hole | Effect on the seed | From the health pages |
|---|---|---|---|
| `--rating-offset D` | rating + D/18 | course rating + D; slope unchanged | D is A2, strokes harder than rated (Sunday Classic on 2026-12-03: about -4.7) |
| `--slope-factor F` | spread × F | slope × F; course rating unchanged | F is A1, the realized slope ratio (the par 3 Fridays before ADR 0037: about 1.3 to 1.5) |

Both may be given in one correction. A1 and A2 are measured against the stored ratings
and are not independent: A2 is measured with the stored slope. So when both are wrong,
correct the slope first and read A2 again from the preview (step 5), which measures A1
and A2 under the corrected ratings.

The factor multiplies the spreads, where ADR 0037 scaled each spread's distance from 1
(`1 + k * (spread - 1)`). Scaling that distance cannot move a slope near 1, a full
course's, and the factor maps directly onto A1.

**Not offered: re-rating a seed from the current model.** It reorders stroke indexes,
which the ROMs hold, and carries every drift since the seed was rated (ADR 0037, Rejected
alternatives).

The invariants, after any correction: a seed's course rating is the sum of its holes'
ratings and its slope the mean of their spreads, as `SeedRating` computes them; its stroke
indexes are as stored.

### 3. The players' indexes

Every player with a counted round on a corrected seed has every step replayed from their
first counted round, under the corrected ratings and the current index rules: adjusted
gross, differential, cut, index after and low mark, stored again. A player with no round
on a corrected seed is not touched. This is `restep_on`'s work (ADR 0037) for a set of
players, without a migration clearing their steps first.

### 4. What players were shown

The **cut-over day** is the first day whose results the correction may change. By
default it is the earliest day not yet closed, normally today's open daily;
`--cutover DAY` sets another, never a closed day.

- **Before the cut-over**, every card, handicap, net card, standing, match and skin stays
  as shown, and so does the index each round was scanned at (ADR 0037's rule).
- **From the cut-over on**, each round's stored index is the replay's, each card is
  filled again (`fill_card` with `refill`) and each day rescored (`score_day`). Rounds
  of the cut-over day already scanned get the corrected handicap, as on 2026-12-02.
- **Every other round** a player scanned from the cut-over on, on any seed, stores the
  index the replay gives them then, as `restep_on` does.

### 5. The preview

A dry run is the default. It runs the whole correction in a transaction and rolls it
back, so the preview and the write cannot disagree. It reports:

- **The seeds**: each one's day and theme, course rating and slope before and after.
- **The players**: each affected player's index now and after, largest change first.
- **The cut-over day**: each card whose handicap changes, and whether the day's
  standing, matches or skins change.
- **The health checks** for the corrected seeds' themes and days: A1 and A2 measured
  again under the corrected ratings, which should come out near 1 and 0.

### 6. The record

Applying writes, in the same transaction:

- a **correction** row: when, who (`users.id`), a required note citing the evidence or
  ADR, the filters as given, the change, the cut-over day, and the seeds resolved;
- for each seed, its **hole ratings and spreads before and after**;
- an **audit log** entry through `server/audit.py` (`correct_ratings`).

`/admin/ratings` lists the corrections; a seed's admin page names those that changed it,
with its ratings before each.

### 7. Undoing it

`--revert N` restores the recorded before-values of correction N's seeds and replays as
in step 3, under a new cut-over, recorded as a correction of its own. It refuses while a
later correction that touched any of the same seeds stands: revert that one first. Shown
results before the revert's cut-over stay as shown, including those the correction
changed.

## Using it

Once built. Every step reads first and writes once.

1. **Read the evidence.** The health page's theme row, or the day's page: A1 or A2 with
   its standard error, over how many days. Take the scope from it: theme, course, par or
   days.
2. **Copy the production database** (`docs/deployment.md`, Restoring the database:
   `litestream restore -o` to a file of your choosing) and **dry-run** against the copy:

   ```bash
   uv run golf-site-correct prod_copy.db --theme "Sunday Classic" --rating-offset -4.7 \
       --note "A2 -4.7 ± 0.7 over 2 days, health page 2026-12-03"
   ```

   Read the seeds, the index changes and the measured A1 and A2 after. If they do not
   come out near 1 and 0, the scope or the size is wrong.
3. **Apply on the server**, with the site stopped so no scan lands mid-correction:

   ```bash
   sudo systemctl stop golf-site
   sudo -u golf /opt/golf-site/.venv/bin/golf-site-correct \
       /var/lib/golf-site/golf_site.db \
       --theme "Sunday Classic" --rating-offset -4.7 --note "..." --admin <name> --apply
   sudo systemctl start golf-site
   ```

   The output names the correction's number.
4. **Check** the health page: the theme's A1 and A2, and the players' indexes on
   `/admin/users`.
5. **If it was wrong**, `--revert N` the same way, after a dry run of the revert.

Then the forward fix, if the error recurs (When to reach for it, step 1).

## Building it

| # | Where | What |
|---|---|---|
| 1 | `golf/ratings/correction.py`, new | `Correction(rating_offset, slope_factor)` and `apply(seed: SeedRating) -> SeedRating`, keeping each hole's par and stroke index; pure, no database |
| 2 | `golf/ratings/correction.py` | `SeedFilter`, the filters of What it does, 1, and its SQL over `seeds`, `seed_holes`, `seed_ratings`, `dailies` and `daily_seeds` |
| 3 | `server/migrations.py`, migration 16 | `rating_corrections` (id, created_at, admin_id, note, filters JSON, correction JSON, cutover_day, reverts, a correction's id or NULL) and `rating_correction_seeds` (correction_id, seed_id, before JSON, after JSON: each hole's rating and spread) |
| 4 | `server/ratings.py`, which owns `seed_ratings` and `seed_hole_ratings` | `correct_seeds(conn, correction, seed_ids) -> list[SeedChange]`: rewrites each seed's hole ratings and its course rating and slope, returning before and after; `restore_seeds` for a revert |
| 5 | `server/round_indexes.py` | `restep(conn, rules, user_ids, from_day, from_at, now)`: `restep_on` for the given players, replaying whatever their steps hold. `restep_on` becomes a call to it after migration 15's clearing, so `correct_slopes` keeps working |
| 6 | `server/dailies.py` | `correct_ratings(db, filters, correction, admin_id, note, cutover, dry_run) -> CorrectionReport` and `revert_correction(db, number, admin_id, note, cutover, dry_run)`: resolve the seeds, correct them, replay their players, fill again and rescore the days from the cut-over, record and audit, in one transaction; a dry run raises inside it to roll back and returns the report |
| 7 | `server/admin_health.py` | The report's A1 and A2 after: `golf/ratings/health.py`'s day fits over the corrected rows, read inside the same transaction |
| 8 | `tools/site_correct.py`, `golf-site-correct DB` | Thin CLI: the filters, `--rating-offset`, `--slope-factor`, `--cutover`, `--note` (required), `--admin NAME` (an admin user, for the record), `--apply`, `--revert N`; prints the report. Entry point in `pyproject.toml`, row in `README.md` |
| 9 | `server/admin_ratings.py`, `server/templates/admin/` | Corrections on `/admin/ratings`; a seed's corrections on its admin page |
| 10 | `tests/unit/test_server_corrections.py` | On a stored-seeds database (`tests/stored_seeds.py`) with daily rounds: an offset and a factor each change only the selected seeds; stroke indexes unchanged; course rating and slope agree with the holes; only affected players' steps change; cards and results before the cut-over byte for byte unchanged; cut-over cards filled again and the day rescored; a dry run leaves the database unchanged; a revert restores the ratings and refuses past a later correction; the audit row |
| 11 | `tests/unit/test_ratings_correction.py` | `apply` and `SeedFilter` |
| 12 | Docs | A proposed ADR: stored ratings can be corrected by this recorded operation, amending ADR 0034's "written once". `data_model.md` (the two tables), `server/CLAUDE.md` (who writes them), `deployment.md` (the runbook of Using it), `implementation_plan.md` (tasks done), and this document's note |

Items 1, 2, 3 and 5 are independent; 4 needs 1 and 3; 6 needs 2, 4 and 5; the rest need
6. About the size of ADR 0037's change, most of it from generalizing that code.

### Decisions to confirm before building

Defaults chosen in the discussion of 2026-12-03, not yet confirmed by jdharms:

| Question | Default | Why |
|---|---|---|
| A command or an admin page | The command | Rare and high-stakes: dry-run on a copy first, then apply on the server. A page with a confirm step can come later |
| The default cut-over | The earliest day not yet closed | Keeping today on the old ratings mixes a corrected index with uncorrected ratings within one day (ADR 0037, Rejected alternatives) |
| The kinds of correction | Offset and factor only | Both keep stroke indexes, which the ROMs hold; re-rating does not |
| Evidence required | A note, required, and no threshold | The health pages give the evidence; a threshold in code would refuse the case nobody foresaw |
| The site while applying | Stopped | No scan lands between the replay and the refill; the stop lasts seconds |

## Exclusion

Not built. A flag on a day, "keep its results, count it toward no index", for days where
no correct rating exists. Small: a column on `dailies`, the filter beside `withdrawn_at`
in the index reads (`counted_on`, `index_on`, and the replay and health queries), and an
audited admin action. Indexes are read by replaying stored rows, so it takes effect at
once and is undone exactly. As a stopgap while an alert is investigated it costs about a
stroke of noise per affected player at today's record lengths (Why correct rather than
exclude), less once records hold 10 rounds.

## What it leaves alone

- **Future seeds.** A correction fixes stored seeds only; the forward fix is the model's
  (When to reach for it, step 1).
- **Shown results.** Nothing before the cut-over changes, by design.
- **Rounds on seeds that were no daily.** Their stored index is what the player held
  when they scanned; only rounds from the cut-over on store the replay's.
