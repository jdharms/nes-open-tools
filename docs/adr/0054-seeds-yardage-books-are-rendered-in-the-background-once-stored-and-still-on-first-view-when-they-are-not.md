+++
status = "accepted"
date = 2026-12-26
area = "site"
permanent = false
revisit_when = "background rendering slows requests or builds measurably, the renders grow large enough to matter to the server's disk, or many books are still rendered on first view"
drafted_by = "Claude"
supersedes = []
+++

# Seeds' yardage books are rendered in the background once stored, and still on first view when they are not

## Context

ADR 0021 has a yardage book's images rendered the first time a book asks for them, into a
cache on disk. That kept rendering out of seed creation, and leaves the wait to whoever
opens the book first. In the 30 days to 2026-12-26, 53 of 696 requests for a book's
metadata took over 300 ms and the slowest 1.3 s, against a median of about 8 ms.

The site is one Python process, and rendering holds the interpreter lock much of the
time. On the development machine a seed page that takes 3 ms took 13.5 ms while books
rendered without a pause.

## Decision

**A background thread renders each seed's book once the seed is stored**
(`server/prerender.py`), into the same cache. Every new seed is queued: generated and
mystery seeds by the request that stores them, and the open daily by the rollover, at the
first look that finds its seed and whenever that seed changes.

**The thread pauses 50 ms after each hole**, so requests are served between holes.

**Rendering on first view stays**, and is the only guarantee. The queue is in memory, and
nothing records whether a book is rendered.

**It is off by default** (`GOLF_PRERENDER_BOOKS`), so tests and development render only the
books they open. The production configuration turns it on.

What ADR 0021 decided stands: the images are a cache of the stored holes and not data, and
creating a seed does not wait for them. This changes only when the cache is usually filled.

## Rejected alternatives

- **Rendering only the dailies' books.** They have the most readers for each book, but
  the player who generated a seed is as likely to be the one who waits, and rendering
  every seed costs little at about 100 seeds a month.
- **Rendering in the request that creates the seed.** It adds the whole wait to
  generation, which ADR 0021 turned down.
- **A queue kept in the database.** It would survive restarts, but what it would save is a
  wait of about a second on the few seeds a restart catches.
- **Filling in every stored seed's book at startup.** Most of the work would be for old
  seeds nobody opens again.

## Consequences

- A book opened a couple of seconds after its seed is stored is ready. One opened sooner
  waits for what is left.
- Books nobody opens are rendered too, at about 200 KB of disk each.
- A release that clears the renders gets the open daily's back at startup. Other books
  render again when opened.
- Code that stores a seed in a new way has to queue it, or its book waits for its first
  view.

## Sources

- `server/prerender.py`, `server/dailies.py`, `docs/yardage_book.md`
- ADR 0021
- The production site's `timings` table, as copied on 2026-12-26
- Session with jdharms, 2026-12-26 (session 2c3b9ead): the background thread as proposed
  by Claude, with jdharms's choice to cover all seeds and not only dailies.
