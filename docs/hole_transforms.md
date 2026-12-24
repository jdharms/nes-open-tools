# Hole Transforms

> **Note**: This document was written by Claude, from a proof of concept and its review
> with jdharms.

A hole transform is a deterministic rewrite of a catalog hole, named in a manifest slot's
`transforms` list (`docs/manifest.md`) and applied in order before `CoursePatch` packs
the course (`unfinished_steps` in `golf/randomizer/build.py`). Generation adds `mirror@1`
and `hazards@2:<water percent>:<seed>` to each slot by the settings' `mirror_chance` and
`hazard_chance`, each hole rolled on its own, with the settings' `water_chance` as the
percent (`docs/manifest.md`, ADR 0025, ADR 0053). `golf-transform` applies any of them to
hole JSON for inspection and for the editor.

| Name | Effect |
|------|--------|
| `mirror@1` | Flips the hole left to right: terrain, attributes, greens, green box, tee and pins |
| `hazards@2:<water percent>:<seed>` | Each bunker or water group becomes water with the percent chance, otherwise sand, whatever it was |
| `hazards-weighted@1:<seed>` | Each group flips to the other kind with p = 0.3 (sand) or 0.5 (water), scaled by `1000 / pixels` above 1000 pixels |

## Layout

- `golf/algorithms/mirror.py` and `golf/algorithms/hazards.py` are the operations, plain
  functions from `HoleData` to a new `HoleData`, usable by the editor as well.
- `golf/randomizer/transforms.py` names them: the `TRANSFORMS` registry, parsing and
  `apply_transforms`. A manifest validates its transform names when it loads, so an
  unknown name or a bad seed fails then, not at build time.
- `golf/randomizer/transform_cache.py` keeps what the registry's transforms compute from
  a hole alone (see **Caching** below).

## Names and versions

A name is `name@version`, with each of its arguments after a colon, the seed last:
`hazards@2:35:1234`. A seed is a decimal integer from 0 to 2^32 - 1 and a percent one from
0 to 100, without leading zeros, so each has one spelling.

A golden test (`tests/unit/test_transforms.py`) hashes each transform's output for
every vanilla hole, so a change that alters it is noticed. A change made on purpose
updates the digests; the transform's own version is bumped only if what it means
changed, for example a hazard style's probabilities. Neither bumps `BUILD_VERSION`: a
seed's holes are stored with it, as built, when it is built (ADR 0021), so a later
release transforming a hole differently changes no existing seed (ADR 0024). A version
can leave the registry once nothing generates it: a stored seed's manifest is read
without checking its transform names.

Order matters: `mirror@1` then `hazards@2:P:N` is a different hole from the reverse,
because the hazard rolls follow reading order. The manifest records the order, so builds
reproduce; choosing a canonical order is generation's job.

## Mirror

- **Tile partners.** `data/tables/mirror_tiles.json` maps each terrain and greens tile
  to its left-right partner. It was curated by hand from Claude's suggestions, and
  nothing generates it. Every map is its own inverse. A tile with no partner is an error
  naming its row and column.
- **Partners are for play and looks, not pixels.** Greens partners are chosen for the
  slope they play as (`$31` right slope and `$33` left slope). 48 of the 113 terrain
  partners are not pixel-exact flips, because the tileset has none: half the lips in
  `$40`-`$55`, most out-of-bounds borders `$80`-`$9F`, the tree edges `$BC`-`$BF`, and
  `$3E` and `$3F`, which map to themselves. The lie comes from the drawn tile and the palette, so a mirrored hole
  plays as it looks.
- **Forests are filled again, not mapped.** The forest tiles with trees, `$A0`-`$BB`,
  have no partners: the four fill tiles repeat in a pattern that only runs one way, so
  a reversed row is not a legal tiling. Each becomes the forest placeholder and
  `ForestFiller.fill_all` (`golf/algorithms/forest_fill.py`, `docs/forest_notes.md`)
  fills the forest again. The fill adds bare `$3F` inner-border tiles where it must:
  19-34 per course over the eight dumped courses, more than vanilla has.
- **Widths line up.** Terrain is 22 tiles wide and greens 24, both even, so reversing
  each attribute row keeps every supertile over its own tiles. Reversing a greens row
  moves every tile to the other column parity, so the rough checkerboard tiles `$29` and
  `$2C` are partners, which keeps the pattern in phase.
- **Coordinates**, from the code that reads them:
  - The green box is a left edge, 24 pixels wide: `x' = 176 - 24 - x`.
  - The tee: `InitHole` starts the ball at the tee's x with fraction `$80`, the middle of
    the pixel (bank 13 `$8173`), and draws the tee blocks at x - 11 and x + 4, centered
    on the same point (`$8F18`). So `x' = 175 - x`.
  - A pin offset `o` is eighths of a pixel into the green box, plus a fixed `$28/256`
    (`$DB3F`). `o' = 189 - o` puts every pin in the mirrored pixel column, within 1/16
    pixel of the exact mirror. Vanilla offsets run 36-144.
  - `y` values, distance, scroll limit and the rest of the metadata are unchanged.
- **Not mirrored.** Only what `HoleData` carries is mirrored, which covers every
  per-hole table at `$DD05`-`$E02F`. The rangefinder's renders show the unmirrored
  hole; a seed's yardage book shows the hole as transformed (`docs/yardage_book.md`).

## Hazards

- **Features from color 3.** The four terrain palettes differ only in color 3, and only
  feature tiles and the tee box draw with it, so a feature is a 4-connected area of
  color-3 pixels (`golf/algorithms/features.py`), with the tee box left out. No tile
  holds two features, but two adjacent tiles of the same kind can belong to different
  features, and only the black outlines at pixel level tell them apart.
- **The palette is the lie.** The ROM takes the lie from the supertile palette
  (`LEFA7`): 1 is fairway, 2 bunker, 0 or 3 water. So sand becomes water by changing
  attributes only, and no terrain tile changes. A feature's kind is the palette under
  most of its pixels.
- **Groups.** Features that share a supertile share its palette, so `feature_groups`
  merges them and each group is redrawn as one. A group that changes kind has every
  supertile it covers repainted, 2 for sand and 3 for water; palette 0 is never written,
  since its color 2 is the HUD text (`docs/seasonal_terrain.md`). A group that keeps its
  kind keeps its palettes, so vanilla palette-0 water stays 0. Groups containing
  fairway, or both sand and water, are left alone.
- **A stable roll stream.** `random.Random(seed)` is rolled once for every group in
  order, before deciding whether to skip it, so a skipped group never shifts the rolls
  of the groups after it.
- **The water percent only sets the bar.** Under one seed a higher percent keeps every
  group a lower one made water and adds more. 0 is all sand and 100 all water, whatever
  the seed; no live catalog hole has a sand or water group that is skipped.
- **Calibration.** 35%, the default, is vanilla's water share: 195 of the 548 hazard groups across
  the eight dumped courses. The weighted style's 0.3, 0.5 and 1000 pixels were picked by
  hand.
- **Not checked.** Nothing checks playability, such as water across the only route to
  the green or in front of the tee. Par, handicap and the difficulty ratings ignore the
  change.

## Caching

Refilling a mirrored hole's forests and finding a hole's features are nearly all of a
seed's build time, and neither depends on a seed. `golf/randomizer/transform_cache.py`
computes each once per hole and keeps it for the life of the process; the registry's
transforms read through it, so the site, `golf-randomize` and `golf-transform` all do.

- **What it keeps:** one `Memo` per kind of result, made with `memo`: a hole's mirror,
  and its `hazard_groups`, which are `feature_groups`
  cut to what `redraw_hazards` reads: each group's kinds, pixel count and supertiles. The
  full groups keep every pixel, about 1.3 MB a hole, so they are not kept. A hole, its
  mirror and both of their hazard groups come to about 42 KB, about 6 MB for the 144-hole
  catalog.
- **Keys** hash every field of the hole, not its `content_hash`: the fill sees terrain
  rows past `terrain_height`, and the mirror copies all of the metadata.
- **A mirrored hole is copied out**, since callers may change the hole they get.
- **Output:** a hit is byte for byte what a miss computes. The golden digests pin what a
  miss computes; `tests/unit/test_transform_cache.py` checks every catalog hole's hits
  against the uncached operations. Tests empty the cache before each test
  (`tests/conftest.py`), so a test that patches a transform's code sees its own output.
- **Prewarming:** with `GOLF_PREWARM_TRANSFORMS` on, the site fills the cache for every
  live catalog hole in a thread at startup (`SeedBuilder.prewarm`). It holds the build
  semaphore one hole at a time and gives way while a build waits, so a build that arrives
  mid-fill waits for at most the hole in progress. Off, each hole fills when a seed first
  draws it.

On the development machine an all-mirrored seed built in about 960 ms before the cache,
and builds in about 880 ms when every hole misses and 65 ms from a full cache; a seed
with no transforms takes about 55 ms either way. A full prewarm takes about 20 s there.

## Adding a transform, a style or a version

Each hazard style is its own transform rather than an argument to one, so each style's
versions move independently and players can be offered several. A number a style reads,
as the water percent is, is an argument (ADR 0053). `redraw_hazards` holds
what the styles share; a style is a `Draw` function in `golf/algorithms/hazards.py`.

- **A new argument:** an `Argument` in `golf/randomizer/transforms.py`, given to
  `_hazard_style`, which passes its value to the style. `examples` tries it at 0 and at its
  maximum in the checks that run every transform.
- **A new style:** write its `Draw` beside `uniform` and `weighted`, register it in
  `TRANSFORMS` as `name@1` with `_hazard_style`, which gives it the cached and uncached
  redraws, and add its golden digests.
- **A new version of a transform:** register `name@2` beside `name@1` and add digests
  for it. `name@1` can be removed once generation no longer draws it; stored manifests
  that name it still load.
- **Any change to shared code** (the forest fill, feature detection, the mirror table)
  that moves a digest: check the new output is what was meant, and update the digests.
  A running site keeps what its cache computed until it restarts.
- **Every `Transform` names its `uncached` operation** beside `apply`. A transform that
  reads no cache passes the same function twice.
- **A transform with work that needs no seed** keeps it in the cache:
  - Add a memo to `golf/randomizer/transform_cache.py`, one line:
    `name = memo("name", operation)`, with `copy_out=True` when `operation` returns a
    hole or anything else mutable. `clear` and `sizes` reach it through the registry.
  - A seedless transform's `apply` calls the memo, and its `uncached` the operation.
  - A seeded one splits its operation, as the hazard styles do: the seedless part goes in
    the memo, and the seeded part takes its result (`redraw_hazards`' `groups`).
  - If prewarming should fill the memo, call it from `warm`.
  - `tests/unit/test_transform_cache.py` walks `TRANSFORMS` and the memos, so it checks
    the new transform and memo with no test of its own: every catalog hole through the
    cache matches the uncached operation, alone and after `mirror@1`, the uncached
    operation fills no cache, and a memo that shares its value returns something
    hashable.

## Inspecting

```bash
uv run golf-transform --list
uv run golf-transform courses/us/hole_05.json mirrored.json mirror@1
uv run golf-transform courses/uk/ courses/uk-wet/ hazards@2:100:42
uv run golf-write nes_open_us.nes courses/uk-wet/ -o uk-wet.nes
```

`golf-editor <hole.json>` opens a written hole directly.

## Candidates

Transforms considered and not built.

- **Shrinking greens.** `golf/algorithms/green_scale.py` already shrinks a green to a
  smaller copy of itself, slopes cropped and pins moved in, and every vanilla green
  shrinks legally at a factor of 0.6 ([feature_brush.md](feature_brush.md#scaling-a-green)).
  Greens shrunk to Pebble Beach's size play about 0.12 strokes a hole harder at skill 3
  ([hole_difficulty.md](hole_difficulty.md#small-greens)). As a transform it would need:
  - **The uncovered ground chosen**, not left to whatever the terrain holds under the
    old green, which varies from light rough to a ring of deep rough and decides much of
    the effect. Light rough everywhere, or the ground round the old green carried in, are
    the obvious choices; either has to look right in the hole's palettes.
  - **A size rule** that suits greens already small, such as a scale drawn within a
    range with a floor on the surface, rather than one target area.
  - **No failure.** `scale_green` raises when a pin has no clear spot; a transform would
    back off the scale or leave the hole as it is.
  - **Its place in the order** beside `mirror@1` and the hazard redraws, and a chance in
    the settings beside theirs (ADR 0025).
