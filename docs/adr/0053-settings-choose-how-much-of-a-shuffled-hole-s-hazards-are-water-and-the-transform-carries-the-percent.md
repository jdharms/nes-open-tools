+++
status = "accepted"
date = 2026-12-23
area = "randomizer"
permanent = false
revisit_when = "a hazard style needs a number that is not a whole percent, or players want to choose which hazards change, not only how many come out water"
drafted_by = "Claude"
supersedes = []
+++

# Settings choose how much of a shuffled hole's hazards are water, and the transform carries the percent

## Context

ADR 0025 gave settings a `hazard_chance`, each hole's chance of having its hazards
shuffled by `hazards@1:<seed>`. On a shuffled hole each bunker or water group came out
water with a chance fixed in the code at 35%, vanilla's share. Issue #58 asks for that
split to be settable, and the daily wants a Thursday whose every hazard is water.

`docs/hole_transforms.md` made each hazard style its own transform "rather than an
argument to one", so a transform's only argument was its seed.

## Decision

**Settings gain `water_chance`**, a whole percent from 0 to 100, 35 by default: on a
shuffled hole, each hazard's chance of coming out water rather than sand, whatever it was.
`hazard_chance` still says which holes are shuffled, so `water_chance` does nothing
without it. A request sets it as it does any field, weighted choices included.

**The transform carries the percent.** Generation writes `hazards@2:<water percent>:<seed>`,
so a slot says all of what was done to its hole. `hazards@1` leaves the registry; stored
seeds that name it hold their holes as built (ADR 0024). At 35, `hazards@2` gives exactly
what `hazards@1` gave from the same seed.

**A transform may take whole-number arguments**, each after a colon, the seed last. A
different way of choosing is still a new style with its own name; a number a style reads
is an argument.

**It joins schema 9**, which no release has issued. A stored seed without the field reads
as 35.

**The generate form and the seed page do not have it yet.** Seeds from the form keep the
default.

## Rejected alternatives

- **An all-water style beside the shuffle.** It serves Thursday and not the issue, and each
  further split would be another name.
- **The percent read from the settings at build time.** A build reads only the course, and
  the same slot would then mean different holes in different seeds.
- **Keeping `hazards@1` for the default split.** Two names for one operation, for a version
  nothing would generate.
- **Weights for sand and water.** Two numbers for one ratio, unlike the chances beside it.

## Consequences

- The site's form can offer the split with no change below it.
- One seed's rolls are the same at every percent, so a higher one only turns sand to water.
- At 100 or 0 a hole comes out the same whatever its seed, so its rounds are rated as one
  terrain.
- Nothing checks that a hole is fair with all its hazards water, as nothing checked a
  shuffle before.
- The ratings do not know the water chance (`docs/competitive/schedule.md`).

## Sources

- Issue #58; ADR 0016, ADR 0024, ADR 0025; `docs/hole_transforms.md`, `docs/manifest.md`
- `golf/randomizer/transforms.py`, `golf/algorithms/hazards.py`,
  `golf/randomizer/data/daily_schedule.json`
- Session with jdharms, 2026-12-23: the setting without its site controls for now, Thirsty
  Thursday in place of Ten-Club Thursday, and schema 9 changed in place for v9.1.0.
