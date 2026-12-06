# Contest Holes: Development Plan

> **Note**: This document was written by Claude from a design by jdharms. It is a plan,
> not built: nothing here exists in the code yet. The open questions at the end are what
> to settle before (or while) building it.

## Goal

Some seeds carry one contest hole: a **long drive** contest on a par 5 or a **closest to
the pin** contest on a par 3, as the vanilla game does in its tournaments. The ROM marks
the hole while it is played, records the contest shot's distance when it qualifies, and
sends it in the scorecard QR code. The site shows the contest hole on the seed page and,
once the seed's results can be seen, who won it.

In scope:

- A chance, set per request, that a seed draws a contest, and which kind; to start with,
  set only in the daily schedule (`golf/randomizer/data/daily_schedule.json`), not on
  the generate form.
- Marking the contest hole in game, mostly as a reminder for stream viewers.
- Recording each player's qualifying distance in SRAM, kept across save and continue.
- Scorecard QR payload protocol version 3, carrying that distance.
- Storing the distance with the round, and showing the contest and its winner on the
  seed page.

Out of scope: prizes or points for winning, contests in modes other than 18-hole stroke
play, more than one contest per seed, and the vanilla game's prize money.

## Terms

- **Contest**: a seed's one contest, a kind and a hole slot, or none.
- **Long drive**: the tee shot's distance from the tee, counted when the ball comes to
  rest on the fairway.
- **Closest to the pin**: the tee shot's distance from the cup, counted when the ball
  comes to rest on the green or goes in (a hole in one is distance 0).
- **Qualifying shot**: the first stroke on the contest hole, meeting its kind's lie
  rule. A whiff counts a stroke without moving the ball, so the next shot is stroke 2
  and nothing qualifies, as with the fairway bit in `round_stats`.
- **Contest value**: a player's recorded distance for the round, or none.
- **Winner**: the round with the best contest value on the seed: the longest drive or
  the smallest distance to the pin.

## The vanilla game

The machinery is mapped in `docs/rom_map.md` ("Long drive and closest-to-the-pin
contests"); in short:

- At tournament round setup (bank 13 `$80E9`), `PickRandomPar5AndPar3Holes` (`$DA55`) draws
  a par 5 for the long drive and a par 3 for closest to the pin into `$0105`/`$0106`,
  only in `GolfGameMode` 1-2. It saves `RngState` before the draw and restores it after.
  Match play uses the same two bytes as holes-won counts.
- `InitHole` (`$DA90`) sets `HoleMatchStatus` (`$0103`) to 1 (long drive) or 2 (closest to
  the pin) on those holes. Everything else keys off that byte:
  - the signpost (bank 12 `$AC46`) writes `$12` (blue) over the banner brick after the
    palette loads, and picks the contest banner art (`$AC5D`);
  - bank 13 `$81A3` skips `StartCourseBgm`, and the signpost plays jingle `$11` (long
    drive) or `$12` (closest to the pin) at bank 12 `$ACF4`;
  - bank 2 `$ADC7` (`L2_ADC7_JudgeContestShot`), reached through the after-every-shot far
    call at bank 13 `$8314` → bank 2 `$AD43`, judges player 1's first stroke.
- Judging is a roll, not a comparison with the field. Long drive needs the fairway and
  at least 260 yards (`ShotDistancePixels` `$82`), then passes `RngState` about 30 / 50
  / 70% of the time for under 280 / under 290 / 290+ yards. Closest to the pin needs the
  green and under 5 course pixels (10 yards) from the flag, and passes about 80 / 70 / 50
  / 30% for 0 / 1 / 2-3 / 4 pixels.
- A pass plays the great shot scene (bank 12 `$B7F0` or `$B807`), then the
  pick-one-of-three prize scene (`$B897`) with amounts by `PlayerRank` from
  `MaybeRankSettingsTables` (`$BD82` long drive, `$BD9A` closest to the pin; `$BD6A` is
  the hole in one's), and bank 9 `$B073` adds the prize to `TotalMoney`.

## Design

### Drawing the contest

- The request gains a contest field. A daily weekday gives it as a weighted `one_of`
  over `none`, `long_drive` and `closest_to_pin`, like the wind profiles.
- Generation draws the contest after the course is otherwise complete, then a slot
  uniformly among the course's holes of the right par (5 for long drive, 3 for closest
  to the pin). The draw must not move any existing seeded draw, so the goldens pinned on
  the live catalog stay put (ADR 0023): either last in the existing stream or from a
  stream of its own.
- The manifest gains a settings field for what was asked and `course.contest`
  (`{kind, slot}` or `null`): a new schema, and a build version bump, since the scan
  route reads what the ROM sends (`docs/manifest.md`, **Versions**). The finish ABI is
  unchanged: the finisher writes nothing for it.

### Marking the hole in game

- A patch replaces `InitHole`'s tournament-mode gate (`$DA95`-`$DAB3`) with a compare of
  `HoleNumber` against the contest slot and kind, written at build time. With no contest,
  the patch is left out of the stack, or writes a slot no hole matches.
- With `HoleMatchStatus` set, the blue brick, the jingle and the great shot scene work as
  in vanilla. The blue overrides the seed's `signpost_color` on that hole only, which
  sets it apart from the rest of the course.
- The vanilla contest banner art is not available: `signpost_random_banner` puts its
  tile pixels over the contest banner bodies (`$AF04`-`$AF8F` and most of
  `$AF90`-`$B01B`) and replaces the selection code at `$AC5D` with a single fixed banner.
- A persistent reminder during the hole is likelier to reach viewers who tune in after
  the signpost: `hud_course_abbrev` shows `RC` in the HUD, and could show a contest
  abbreviation instead on the contest hole.

### Recording the distance

- The recorder replaces the `JSR L2_ADC7` at bank 2 `$AD43`. That one splice removes the
  vanilla roll, great shot scene and prize, and puts the recorder at the after-every-shot
  point that runs on hole-outs too, in the bank the QR and `round_stats` code already
  live in.
- It records for the current player (both players, unlike vanilla's player 1 only), in
  `GolfGameMode` 0 only, never in training or a replay, as `round_stats` gates.
- **Long drive**: the shot's distance from its start. The game's own readout is
  `ShotDistancePixels` × 2 yards (`UpdateShotDistanceReadout`, bank 13 `$A246`), whole
  course pixels. Vanilla's longest-drive stat (bank 2 `$AD74`) uses the same value, but
  only for a driver and for the fairway or the green.
- **Closest to the pin**: the distance from the ball to the flag. The course pixel is 2
  yards, too coarse for this contest. `BallX`/`BallY` carry 16 fraction bits, and the
  putting view draws the green at 8 screen pixels to the course pixel (one green tile
  per course pixel), so 1/8 course pixel (9 inches) is a resolution the game already
  draws at.
- The value is kept in 1/8 course pixel units, 16 bits, for both kinds, with `$FFFF` for
  no qualifying shot. The site shows yards (long drive) and feet (closest to the pin)
  from it.

### Save and continue

The value is live state, so it is kept like `round_stats`' counters: live bytes per player,
and a snapshot per save slot copied by the same wrappers on the save and load far calls
(`docs/scorecard_qr.md`, **Save and continue**). That is 2 bytes a player live and 4 per
save slot, 12 in all. The gap `round_stats` uses (`$6C0E`-`$6C1F`) is full. The vanilla
tournament records (`$6C20`-`$6F04`) cannot be reached once `menu_trim` leaves only
stroke play.

### Scorecard QR, protocol version 3

42 bytes, the ceiling for version 5-M (`docs/scorecard_qr.md`, **QR parameters**):

| Bytes | Size | Field |
|---|---|---|
| 0-34 | 35 | As version 2, with version byte `$03` |
| 35-36 | 2 | Contest value, little-endian; `$FFFF` none |
| 37 | 1 | Reserved, zero |
| 38-41 | 4 | HalfSipHash-2-4-32 over bytes 0-37 |

- 56 base64url characters, an 82-character URL of the 84 the QR holds. `/s/` tells the
  versions apart by length: 48, 52, 56.
- The MAC'd region is 38 bytes: 9 words and a 2-byte tail, the length byte at 38
  before hashing.
- This takes the last of the QR's headroom; a later field needs version 5-L or a
  larger QR.
- A seed with no contest still sends version 3, with `$FFFF`.

### The site

- `rounds` gains a nullable contest value; the payload length check widens to 36, 39 or
  42, which in SQLite means rebuilding `rounds` and `voided_rounds` as migration 5 did.
  The value is NULL for version 1 and 2 rounds, never "none".
- The contest hole is known from the seed, so `round_holes` does not store it.
- The seed page marks the contest hole in the course overview (the holes table) and in
  the summary card at the top.
- The winner shows only where the seed's scores show: an open daily hides them until the
  viewer records a round (`scores_hidden`), and the winner with them.
- Wording on the site is jdharms's; implementation uses string keys only.

## Work order

1. Settle the ROM questions below that block the design: the free SRAM, `$059A`, the
   hole-in-one lie, the music.
2. The `InitHole` patch and the recorder patch, tested under py65 as `round_stats` is,
   with the splice originals checked against the vanilla ROM.
3. Save and continue for the value.
4. QR protocol 3: the oracle in `golf/qr/`, then the 6502 port and its differential tests.
5. The manifest schema, generation's draw and the daily schedule.
6. The migration, the scan route and the round's storage.
7. The seed page: the contest hole and the winner.
8. The in-game reminder beyond the blue brick and jingle, if wanted.
9. An emulator playthrough of a contest hole of each kind, then the docs: `scorecard_qr.md`,
   `manifest.md`, and an ADR for the payload change.

## Open questions

### To confirm in the ROM (Mesen)

- **Music after the jingle.** A contest hole skips `StartCourseBgm` at bank 13 `$81A3`.
  `StartCourseBgm` is also called at bank 13 `$87AB` in the shot-setup flow, so the course
  theme probably resumes at the first shot. Confirm, and confirm `music_import` leaves the
  jingles `$11`/`$12` intact, which `docs/music_format.md` implies.
- **The `$059A` gate.** Bank 13 `$830F` skips the after-every-shot far call, and so the
  recorder, when `$059A` is nonzero. What `$059A` means, and whether any stroke play shot
  could skip recording this way.
- **The hole in one.** What `BallLie` holds when the recorder runs after a ball goes in,
  and whether the ball's position then is the cup's.
- **The SRAM.** Whether `$6C20`-`$6F04` is free in a `menu_trim`med ROM: what CLEAR
  SAVED DATA and save initialization write there, swept in the debugger, not assumed
  from a byte search.
- **The fraction bits.** That the ball's fractions at rest give a stable, meaningful
  sub-pixel distance for both kinds, and how the flag's position lines up with the cup
  the putting view draws (`GreenFlagX + $40`).
- **The great shot scene**, if it is kept: whether A or B skips it, how long it runs,
  and whether it leaves anything (music, palette, sprites) the hole's play depends on.
- **Banner pattern slots.** Whether `signpost_random_banner`'s new tiles take pattern
  slots the vanilla contest banners draw with, which decides whether restoring a contest
  banner is only a matter of space.

### Design decisions for jdharms

- **The great shot scene on a qualifying shot**: fun on stream, but time in a competitive
  round, and "great shot" on a barely qualifying drive.
- **The in-game reminder**: the blue brick and jingle alone, the HUD abbreviation, or the
  contest banner art back on the signpost (which needs its space found).
- **Ties**: shared, or the first round received. The 1/8 pixel value makes them rarer,
  but the site shows rounded yards and feet, so a tie can show as different numbers or
  a win as a tie.
- **Units shown**: yards for drives and feet for the pin, or yards for both, and how
  many decimals.
- **The long drive's lie rule**: the fairway only, as vanilla, or the fairway or green,
  as `round_stats`' fairway bit and vanilla's longest-drive stat count it.
- **Any club, or the driver only**, for the long drive. Vanilla's contest takes any
  club; its longest-drive stat counts only the driver.
- **No hole of the drawn kind**: a course with no par 5 (or no par 3) falls back to the
  other kind, or to no contest.
- **Weights**: the chance of a contest and of each kind per weekday, and whether it
  stays daily-only or reaches the generate form or request files.
- **Where the winner shows**: the seed page's rounds section, the summary card, the
  daily results, the round page (the player's own value), the yardage book's contest
  hole.
- **Two-player ROMs**: a player 2 round is a teammate's round in slot 1 of the
  downloader's entry; whether it can win the seed's contest.
- **What the reserved payload byte is for**, or whether to spend it on something else
  now that the QR is full.
