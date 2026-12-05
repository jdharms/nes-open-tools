+++
status = "accepted"
date = 2026-12-05
area = "randomizer"
permanent = false
revisit_when = "a course or hole needs more than one credited author, or contributors want to set their own displayed name"
drafted_by = "Claude"
supersedes = []
+++

# A community hole credits its author by a slug the registry names and the site pairs with an account

## Context

ADR 0027 put a community hole's credit in its catalog entry's `author`, a free-text
handle. A seed copies that text into `seed_holes.author` when it is stored and never
changes it (ADR 0024), so the first community seed would fix whatever the text said. The
people credited are site players too, and jdharms wants to tie each author to their site
account. Their Discord display names can change at any time, so neither the credit nor
the pairing can rest on a name matching.

## Decision

- **A credit is an author slug.** A community hole's `author` and a community course's
  listed `author` are a slug matching the owner pattern, never a display name. A loose
  hole's slug is also its lineage's owner.
- **Author slugs are numbers, `c0001`, `c0002`, ...,** in the order authors are added,
  never a handle and never reused; `c0000` is reserved, a nod to Nintendo. The slug is
  permanent in hole ids, seeds and paths, so a contributor who leaves a username behind
  is shown only by the name, which can change.
- **A checked-in registry names each author.** `data/catalog/authors.json` maps each slug
  to the name the site shows, which jdharms sets and may change at any time
  (`golf/randomizer/authors.py`). Publishing refuses a credit the registry does not list,
  and `golf-community check` reports one.
- **Pages show the registry's name for the stored credit.** A seed keeps storing the
  credit, now a slug, in `seed_holes.author`; the seed page shows the name the registry
  gives it now, or the stored text itself when the registry has none (as for `Nintendo`).
  Like a hole's curation display name, this is read at render, a deliberate exception to
  pages reading only the seed's stored row.
- **The site pairs an author with an account.** Table `author_accounts` (migration 16,
  `server/author_accounts.py`) holds an author slug and a `users.id`, one to one, which
  a Discord rename leaves untouched. An admin pairs from an account's admin page and
  unpairs from `/admin/authors`; both are audit-logged.
- **One author per course or hole.** A course's holes take its author unless a hole names
  its own, as ADR 0027 has it.

## Rejected alternatives

- **The Discord display name as the credit.** It changes under us, and a stored seed
  would keep a stale one.
- **The paired account's live Discord name as the shown name.** Follows renames, but
  jdharms would not control what the site says, and an unpaired author would show
  nothing better than a slug.
- **The pairing in the repository**, by Discord id beside the registry. Versioned with
  the catalog, but it puts account ids in git and needs a deploy to change.
- **Storing the name in the seed as issued.** Matches the rest of the seed row, but a
  corrected or changed name would never reach seeds already made.

## Consequences

- Before publishing a contributor's first hole, their slug and name go in the registry.
- Changing a shown name is an edit to `authors.json` and a deploy; no seed or catalog
  entry changes.
- The pairing is not used for anything yet beyond the admin pages; credit on public
  pages comes from the registry alone.
- A registry entry should not be removed while a published hole credits it; the seed
  page would fall back to the slug.

## Sources

- ADR 0021, ADR 0024, ADR 0027; `docs/community_holes.md`
- `golf/randomizer/authors.py`, `golf/randomizer/community.py`, `server/author_accounts.py`,
  `server/views.py`
- Session with jdharms, 2026-12-05 (6ef41fe3-1a16-4123-9344-c3c247c739d3): the
  community-holes readiness review and their choices of a name they set, pairing on the
  site, one author per hole, and looking the name up at render with a fallback; later,
  numbered author slugs, with c0000 reserved and c0001 theirs.
