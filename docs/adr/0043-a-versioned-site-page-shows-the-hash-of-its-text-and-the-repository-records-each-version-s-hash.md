+++
status = "accepted"
date = 2026-12-05
area = "site"
permanent = false
revisit_when = "a versioned page needs its earlier versions served, or a contributor disputes which text they agreed to"
drafted_by = "Claude"
supersedes = []
+++

# A versioned site page shows the hash of its text, and the repository records each version's hash

## Context

Contributors agree to the contribution policy before their holes are published, and
jdharms keeps each record of that outside the repository (ADR 0040). A record naming
"version 1.0" is only as good as the claim that version 1.0 always meant the same words:
the page is a Markdown file anyone with push access can edit, and a label says nothing
about the text. ADR 0040's rejected signed-token design hashed the agreement's exact text
for the same reason.

## Decision

- **A page's frontmatter may give a `version`** (`version = "1.0"`), which makes it
  versioned. Collections cannot be.
- **Its hash is the SHA-256 of its Markdown body**: everything after the line closing the
  frontmatter, as UTF-8 with LF line endings. The frontmatter is left out, so moving or
  retitling the page in the nav is not a new version; the source rather than the HTML is
  hashed, so a change to the template or the Markdown renderer never changes it. Anyone
  can check it from a checkout:
  `sed '1,/^+++$/d' <page>.md | sha256sum`.
- **The page shows its version and full hash** in a footer (`page.version`).
- **`server/content/pages/versions.toml` records each version's hash**, append only.
  `PageCatalog.load` refuses a versioned page whose version is not recorded, or whose text
  no longer matches its version's hash, so the site will not start, and the tests fail,
  on text changed without a new version. It also refuses two versions of one page
  recording the same text. `golf-site-page-version record <page>` adds an entry and will
  not change one; `show` lists every versioned page's state.
- **A consent record names the version and the hash** shown on the page when the
  contributor agreed.

## Rejected alternatives

- **The version label alone.** Nothing ties the label to words.
- **Hashing the whole file.** Simpler to check, but a nav change would need a new version.
- **Hashing the rendered HTML.** Changes with every template or renderer change.
- **A short hash on the page.** Easier to read, but weaker evidence, and showing less
  than the whole of it can look like hiding it.
- **Serving every earlier version.** Git history holds them; nobody has asked.

## Consequences

- Every edit to a versioned page's text, a typo included, is a new version recorded with
  `golf-site-page-version record`.
- Editing a recorded hash is not prevented by the code, only visible in git history,
  which is the same footing ADR 0040 puts consent records on.
- The contribution policy's version 1.0 was recorded from the text as deployed before
  this record; git history shows it unchanged since.

## Sources

- ADR 0040; `server/pages.py`, `tools/page_version.py`, `server/content/pages/versions.toml`
- Session with jdharms, 2026-12-05 (6ef41fe3-1a16-4123-9344-c3c247c739d3): their plan of a
  `versioned` frontmatter flag, the hash shown at the foot of the page, and a mapping of
  versions to hashes in the repository.
