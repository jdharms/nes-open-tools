+++
status = "accepted"
date = 2026-12-05
area = "randomizer"
permanent = false
revisit_when = "community holes start arriving from contributors jdharms does not know personally"
drafted_by = "Claude"
supersedes = []
+++

# Contributors agree to a published contribution policy and their consent is kept outside the repository

## Context

The first community holes good enough for the randomizer are ready to publish (ADR 0027,
`docs/community_holes.md`). Publishing is permanent: a published id, its frozen file
and its entry never change (`docs/catalog.md`, guarantee 2), and a seed keeps the holes
it was built with for good, stored with it as built (ADR 0021, ADR 0024). Withdrawing an
entry stops new seeds drawing it, but every seed already issued keeps the hole, in its
stored holes, its unfinished IPS and the rounds played on it.

So a contributor's agreement has to be in place before their hole is published, and has
to say plainly what withdrawal can and cannot undo. The question was how much the
project should do to record that agreement, and whether the record should be one that
could not be accused of being forged.

Anything the site stores, jdharms could also have written: the database, a click-through
row, an audit log entry and a file committed to the repository are all under their
control. A record that proves the contributor agreed has to carry a signature from a
third party who knows the contributor's identity. A design meeting that bar was worked
out and tested on 2026-12-05 (the first rejected alternative), but every current
contributor is someone jdharms knows, and the flow would cost a pairing step, a consent
page, a Discord sign-in per hole and a check in publishing before the first hole could
ship.

## Decision

- **A published contribution policy is the agreement.** The site publishes a
  contribution policy beside its privacy policy, as a page under
  `server/content/pages/`, written by jdharms. It covers at least the license a
  contributor grants (including transforms, manual edits and later versions of the
  hole made by the project), credit, withdrawal and what withdrawal does not undo.
- **Consent is per hole and is kept by jdharms, outside the repository.** They record
  each contributor's agreement for each hole they send, in whatever form the
  conversation took (for example a Discord message). Nothing in the repository or the
  site's database records consent, and `golf-community` does not check for any.
- **A contributor's later versions and the project's edits need no new consent.** The
  policy grants editorial control, so consent covers the lineage, not one version of it.
- **Holes are withdrawn on request.** When a contributor asks, the hole's lineage is
  withdrawn from the catalog (`"withdrawn": true`, `docs/catalog.md`), so no new seed
  draws it, and `golf-community withdraw` is how that is done.
- **Seeds already issued are not changed.** A withdrawal never removes a hole from a
  stored seed, its IPS, its yardage book or its rounds; the policy says so up front.

## Rejected alternatives

- **Consent proved by a Discord-signed OpenID Connect ID token.** Turned down for now as
  more machinery than a handful of known contributors need; it is the design to build
  when the revisit condition is met. Kept here in enough detail to start from:

  - *Why it is unforgeable.* Discord signs the token with its own private key. With the
    `openid` scope, the authorization-code exchange returns an `id_token` carrying a
    `nonce` the site chose. If the nonce is a hash of what the contributor agrees to, the
    token says, under Discord's signature, that this Discord account went through sign-in
    to agree to exactly that, at that time. jdharms cannot produce one without the
    contributor completing a Discord sign-in in their own browser. The site keeps no
    Discord tokens (`server/auth.py` uses the access token once and keeps no refresh
    token), and OpenID Connect requires a refreshed ID token's nonce to equal the
    original's, so no stored credential could mint a token for a new nonce either.
  - *Tested 2026-12-05* against the site's dev Discord application, with a throwaway
    probe serving the dev app's registered redirect (`http://127.0.0.1:8000/auth/callback`).
    Discord's discovery document
    (`https://discord.com/.well-known/openid-configuration`) lists
    `id_token_signing_alg_values_supported: ["RS256"]`, a `jwks_uri` of
    `https://discord.com/api/oauth2/keys`, and response types `code` and `token` only. An
    authorize request with `scope=identify openid` and a `nonce` returned, from
    `POST /api/v10/oauth2/token`, the keys `access_token`, `expires_in`, `id_token`,
    `refresh_token`, `scope` and `token_type`. The ID token's header was
    `{"alg": "RS256", "typ": "JWT", "kid": ...}` and its claims `iss`
    (`https://discord.com`), `aud` (a list holding the app's client id), `iat`, `exp`
    (an hour after `iat`), `auth_time`, `nonce` (exactly as sent), `at_hash` and `sub`
    (the user's Discord id). Its RS256 signature verified against the JWKS key with that
    `kid`, checked with a standard-library PKCS#1 v1.5 comparison (no JWT library is a
    dependency).
  - *Design.* The nonce is a hash of the hash of the agreement's exact text (not a
    version label, which could be argued to mean other words), the lineage, and the
    content hash of the version the contributor submitted. Consent is per lineage and
    needed only at first publication. A course could be one consent whose nonce hashes
    its list of lineages. The flow: jdharms opens a request on an admin page by
    uploading the working copy, which the site normalizes as publishing does (`visible`,
    then `content_hash`) and addresses to the author's paired site account; the
    contributor sees it on `/me`, with the hole rendered as the rangefinder draws it, the
    agreement's full text and its hash, and an agree button that runs Discord sign-in
    with `openid`, the nonce and without `prompt=none`, so Discord shows its consent
    screen. On return the site checks the signature, the nonce, `aud`, and that `sub` is
    the paired account's Discord id, never keeps the refresh token, and stores the token
    with the JWKS key that verifies it, since Discord rotates its keys. The record is
    exported and committed with the hole, for example
    `data/catalog/consents/<owner>/<slug>.json`, and `golf-community` refuses a first
    publication without a valid one. It needs author-to-account pairing first, and every
    contributor to have a site account.
  - *What it does not prove.* That the contributor read the agreement, only that they
    signed in to agree to it, as with any click-through.

- **A link to the contributor's Discord message.** Discord holds the message under the
  contributor's account, but either party can delete it, and then the link proves
  nothing; a screenshot of it can be faked.
- **A click-through on the site alone, stored in the database or committed to the
  repository.** jdharms could write the same row or file themselves, so it proves nothing
  to someone who doubts them. Committing it puts later edits in history but not the
  first write.
- **A trusted timestamp (OpenTimestamps, RFC 3161) over the record.** Proves when a
  record existed, not who made it.
- **An email from the contributor, kept with its DKIM signature.** Unforgeable and
  checkable later, but it needs the raw message and the signing key archived, and keeps
  the contributor's email address. The Discord token does the same job with one click.
- **A signed commit or pull request from the contributor's own GitHub account.** Real
  non-repudiation, but few players have a GitHub account with a signing key.

## Consequences

- Nothing in the repository or on the site shows that a contributor agreed; that rests
  on jdharms' own records and the published policy.
- `golf-community` needs a `withdraw` command, and the policy page has to exist before
  the first community hole is published.
- No site work is needed for consent: no consent page, no consent table and no change to
  Discord sign-in. Author-to-account pairing is still wanted for credit, independently.
- If the revisit condition is met, holes published before then have no signed record;
  the signed flow would apply to new lineages from its start.

## Sources

- ADR 0021, ADR 0024, ADR 0027; `docs/catalog.md`, `docs/community_holes.md`
- `server/auth.py`, `server/content/pages/privacy-policy.md`
- [Discord OAuth2 documentation](https://docs.discord.com/developers/topics/oauth2.md);
  [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0.html)
- Session with jdharms, 2026-12-05 (6ef41fe3-1a16-4123-9344-c3c247c739d3): the
  community-holes readiness review, the probe against the dev Discord app, and their choice
  of a published policy and their own consent records, with withdrawal on request and no
  change to issued seeds.
