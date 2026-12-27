+++
status = "accepted"
date = 2026-12-26
area = "randomizer"
permanent = false
revisit_when = "players find the back-to-back par 3s or par 5s unwelcome, or want the same mix from Mario Open's courses"
drafted_by = "Claude"
supersedes = []
+++

# French Vanilla mixes NES Open's three courses hole by hole, each hole at its own number

## Context

jdharms asked whether a par 72 could be made by taking each hole of NES Open's three
courses in its own spot: a first hole first, a second hole second. There are many. A
community member named the idea French Vanilla. ADR 0025 fixes the modes settings may
hold at five, and the rules this needs (`slot`, `count`, `no_consecutive`) are building
blocks a request may not write.

Each slot has only three holes to choose from, so rules about neighboring holes weigh far
more than they do on the whole pool. UK 17 is a par 3 where US 16 and Japan 16 are too, so
with par 3s kept apart it can only follow UK 16, which in turn decides 12, 13 and 18.
Drawn through the generator, 3,000 seeds for each set of rules, with at most seven holes
from a course (an even draw gives every hole 33%):

| Rules | UK 17 | UK 18 | UK 12 | Rarest to most common hole | Courses |
|---|---|---|---|---|---|
| Par 3s and par 5s kept apart | 14% | 19% | 44% | 14-45% | 305,307 |
| Two par 3s may meet | 22% | 18% | 41% | 18-43% | 457,134 |
| Two par 3s or two par 5s may meet | 28% | 31% | 35% | 28-37% | 828,142 |
| Kept apart, three in a row from a course allowed | 24% | 29% | 42% | 24-46% | 1,035,274 |

## Decision

`french_vanilla` is a sixth course mode, a named rule like the others (ADR 0025), which
stays in force. Its course has:

- NES Open's vanilla holes, each at the number it has on its own course;
- the pars of a standard course: four par 3s, ten par 4s and four par 5s, two par 3s and
  two par 5s on each nine;
- at most two par 3s in a row, and at most two par 5s;
- at most seven holes from one course, so at least four from each;
- never three holes in a row from one course.

It names its own holes, so like a vanilla course it takes no expert cap and no new-hole
minimum. The generate form hides those and the sources, and asks for NES Open alone.
Transforms, wind, music and club rules apply as they do to any mode.

## Rejected alternatives

- **Par 3s and par 5s kept apart, as on a standard course.** UK 17 came up on 14% of
  seeds and UK 12 on 44%.
- **Only par 3s allowed to meet.** UK 18, UK 13 and UK 17 stay rare.
- **Exactly six holes from each course.** With par 3s and par 5s kept apart it leaves
  41,316 courses to 305,307, and the odds of each hole are no more even.
- **Three in a row from one course allowed.** 77% of seeds then had such a run, and the
  mode is meant to feel mixed.
- **Three par 3s or par 5s on one nine and one on the other.** Alone it made the odds no
  more even, and 55% of seeds lost their 36 on each nine.
- **Letting requests write `slot` and `count`.** ADR 0025 turned that down, and one named
  mode does not reopen it.

## Consequences

- About 31% of seeds have two par 3s in a row and 49% two par 5s, which no other full
  course has.
- Players need only the NES Open ROM.
- A slot has three holes, so a player who rolls many of these sees every hole often.
- `Problem.mix` seldom changes these courses, since most changes it tries put a hole in
  the wrong slot: at 800 steps it moves 1.6 holes on average and leaves 23% of courses as
  the search found them. The odds above are as generated, mixing included. Were every
  course equally likely, the rarest hole would come up on 23% of seeds and the most common
  on 40%, so a mix that moved more would make the odds a little less even.
- What the name means is fixed by its rule. A change to it is a new version of the name,
  as ADR 0025 says of rolled rules.

## Sources

- ADR 0025, ADR 0042; `docs/manifest.md`, **Constraints**
- `golf/randomizer/rules.py`, `server/forms.py`, `tests/unit/test_compose.py`
- Session with jdharms, 2026-12-26: the mode, its name, its place in the mode list, and
  both kinds of pair allowed.
