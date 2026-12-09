+++
status = "accepted"
date = 2026-12-09
area = "randomizer"
permanent = false
revisit_when = "players report a missing-band profile plays unlike vanilla without that band, or a turning wind reads as noise rather than a turn"
drafted_by = "Claude"
supersedes = []
+++

# Wind profiles that leave out a band, and a wind that turns a step a hole

## Context

ADR 0018 gave a seed a speed profile and a direction profile. Every speed profile but
`vanilla` and `moderate` is an intensity per hole, and every direction profile but
`vanilla` is a cone around a center. It said to revisit the decision when a profile was
wanted that neither could express. jdharms wanted two kinds that neither can:

- A round that plays like vanilla, except that one band of speeds never comes up.
- A wind that turns round the compass a step at a time over the round.

`InitHole` deals a speed anchor from a nibble and takes 11-15 down to 3-7, so anchors
3-7 come up twice as often as 0-2 and 8-10 (`docs/wind.md`, **Hole anchors**). Vanilla
is about 5/16 gentle, 7/16 moderate and 4/16 strong.

## Decision

**Missing a band.** `no_gentle`, `no_moderate` and `no_strong` are speed profiles. A
hole keeps the anchor its wind seed deals unless that anchor is in the missing band.
If it is, the hole is dealt an anchor again from the seed's speed stream, at
`InitHole`'s odds over the anchors left. That is the same as rolling the game's odds
until an anchor misses the band. The band odds that follow:

| Profile | Gentle | Moderate | Strong |
|---|---|---|---|
| `no_gentle` | - | 7/11 | 4/11 |
| `no_moderate` | 5/9 | - | 4/9 |
| `no_strong` | 5/12 | 7/12 | - |

**A turning wind.** `veering` and `backing` are direction profiles, with no cone. Hole 1
gets a direction drawn from all 16. Each later hole turns one step from the hole
before: clockwise under `veering`, counterclockwise under `backing`. The exceptions are
two holes, drawn from holes 2-18, that keep the direction of the hole before. The two
can be back to back. Fifteen steps over seventeen changes visit every direction once,
the held holes repeating one.

## Rejected alternatives

- **Rerolling a missing band evenly**, choosing between the two bands left, then an
  anchor within it. jdharms chose the game's odds. They tilt `no_gentle` and `no_strong`
  toward moderate and `no_moderate` toward gentle, and keep each profile close to
  vanilla.
- **A missing-band profile as an intensity curve.** An intensity mixes bands by fixed
  odds, and cannot keep the anchor a hole's wind seed deals.
- **One turning profile that draws its way round per seed.** Two names keep each
  profile a plain string, as `headwind_out` and `tailwind_out` do (ADR 0018). A mystery
  request (ADR 0016) can weight the two if a random way round is wanted.
- **A turning wind drawn through a cone.** The cone's noise would hide a one-step turn.

## Consequences

- There are 11 speed and 7 direction profiles, 77 pairings.
- A speed profile is no longer always an intensity curve, and a direction profile no
  longer always a cone: ADR 0018's consequences now hold only for the profiles it
  lists.
- A missing-band hole whose anchor stands keeps the coupling of direction and speed
  under a `vanilla` direction (`docs/wind.md`, **Direction and speed are coupled**). A
  hole dealt again does not.
- Under a turning wind, the wind blows each of the 16 directions on at least one hole
  of the round, in compass order. How much a direction matters on a hole still depends on its
  speed and on the line of the shot.

## Sources

- `docs/wind.md` (**Hole anchors**), `docs/wind_profiles.md`, ADR 0018
- `golf/randomizer/wind.py`, `tests/unit/test_wind_profiles.py`
- Session with jdharms, 2026-12-08
  (https://claude.ai/code/session_01Rn2bVwLcYHDEfGX71WHcpg): the three missing-band
  profiles and the game's odds for the reroll, the turning wind with its two holds
  allowed back to back, and veering and backing as two profiles.
