+++
status = "accepted"
date = 2026-12-18
area = "tooling"
permanent = false
revisit_when = "keeping the Rust physics in step with the Python costs more than the solves it saves, the solver is dropped for good, or something players use, such as the site, needs the native library"
drafted_by = "Claude"
supersedes = []
+++

# The difficulty solver has an optional Rust backend that must match the Python model exactly

## Context

Solving a hole's difficulty took minutes to over half an hour under PyPy with 16
workers, and all 144 vanilla holes took two to three nights (ADR 0012). Nearly
all of that is playing shots and scoring landings, not deciding what to play. Any
further work on the solver, such as the other pins, wind, or trees in the
behind-the-golfer view, multiplies the solves needed.

ADR 0011 kept one Python model that reproduces the ROM exactly, and foresaw a faster
second implementation checked against it.

jdharms has not decided to take the solver up again. This speed is needed for that, but
is not by itself a reason to: ADR 0012 stands, and so do the results it kept.

## Decision

The solver's hot paths have a second implementation in Rust, in
`golf/difficulty/native/`: calm shots to rest, the landing screen, the putt scores and
the value sweeps.

- **It is optional.** `golf-difficulty --native` builds it with Cargo on first use.
  Without the flag nothing needs Rust, and nothing on the site uses it.
- **Python is the reference.** `golf/physics/` stays the model checked frame by frame
  against the ROM. The Rust returns only where a shot ends up.
- **The two must match exactly**, every register a shot ends with, not nearly. Both write
  the same landing and green table caches, so a difference would outlive the run that made
  it. `tests/integration/test_difficulty_native_rom.py` plays seeded shots in both, aimed
  at the rare branches: the cup, the flagstick, water skips, plugged lies, trees.
- **The crate has no dependencies** and is loaded with `ctypes`, so it builds offline and
  the same library serves CPython and PyPy.

## Rejected alternatives

- **PyPy alone.** It needs no second copy of the physics, but a solve of the US 2nd takes
  about five minutes where the Rust takes under one.
- **Rust in place of the Python physics.** One copy to maintain, but the Python is what
  is readable, traces every frame for the ROM comparison, and runs on a machine without
  Cargo.
- **A Python extension module** (PyO3 and maturin). It brings dependencies and a build
  step into installing the repository, and a build for each interpreter, for an interface
  of five functions.
- **Nearly equal physics**, such as floating point or a vectorized approximation. ADR 0011
  turned this down for the model, and a solve's shared caches make it worse here.

## Consequences

- A change to the solver's shot physics is made twice. A missed one shows up as a failing
  comparison, as long as the machine has Cargo and the ROM; without either, the tests skip.
- Wind is not in the Rust: a shot with wind is played by the Python.
- Equally good intents can be ordered differently by the two, so the putt a solve names
  for a green state may differ where several tie. Values agree to rounding error.
- `golf-check` runs rustfmt and Clippy when Cargo is installed, and says so when it is not.
- Solves with behind-the-golfer trees differ from the kept results, so a solve records the
  setting and `golf-difficulty-report` says which holes had it.

## Sources

- `docs/hole_difficulty.md`, **Native solver** and **Behind-the-golfer trees**.
- `golf/difficulty/native_solver.py`, `golf/difficulty/native/`,
  `tests/integration/test_difficulty_native_rom.py`.
- ADR 0011 and ADR 0012.
- Session with jdharms, 2026-12-18 (523856cb): the review of the branch, and that
  resuming the solver is undecided.
