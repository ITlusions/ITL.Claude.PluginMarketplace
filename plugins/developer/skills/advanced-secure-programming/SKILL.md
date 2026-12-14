---
name: advanced-secure-programming
description: Advanced secure-programming practices beyond basic hygiene - OAuth2/OIDC/JWT token lifecycle and validation pitfalls, grant-type security tradeoffs, blast-radius-bounded credential sharing, supply-chain security, cryptography usage rules, and explicit threat-modeling. Use when designing authentication/authorization flows, choosing between OAuth2 grant types, reviewing token/JWKS validation code, evaluating dependency/supply-chain risk, or writing a security-model document for a system. Companion to the `python-app-guidelines` skill's basic "Secure coding" section - this one is deeper and protocol/design-focused, not line-level hygiene.
---

# Advanced Secure Programming

## Purpose

Design-level and protocol-level secure-programming guidance - the decisions that are hard or
impossible to fix later (which OAuth2 grant type, how tokens are validated, how much blast
radius a shared credential has) rather than line-level hygiene (which `python-app-guidelines`'
"Secure coding" section already covers: no secrets in env vars/argv, negative controls, no
`shell=True`). Read that section first if you haven't - this skill assumes it.

## Token and session lifecycle

- **Short-lived by construction, not by policy.** A token that expires in minutes because the
  issuing grant type genuinely has no refresh token (e.g. `client_credentials`,
  `refresh_expires_in: 0`) cannot be kept alive past that window no matter what the holder does
  - that's a stronger guarantee than "we rotate it every N days by convention," which depends on
  someone actually doing the rotation. Prefer the former whenever the grant type/flow allows it.
- **Know which grant types get a refresh token and which don't** before assuming "the token
  expired, just refresh it" is available - `client_credentials` and often device-code flows
  don't carry one; a flow with no refresh token means expiry requires a full re-authentication,
  not a silent refresh, and code that assumes otherwise will fail at exactly the wrong moment
  (mid-automation, unattended).
- **A client's identity mapping is usually fixed, not per-request.** Many external-auth systems
  bind one client/credential to one fixed downstream identity (e.g. "this `client_id` always
  resolves to this specific service account") - you cannot vary the resulting identity per
  request on the same credential. If a system needs a human path and a machine path for the
  same capability, that often means two separate client registrations (one confidential, one
  public) are required, not one client handling both, because the two grant types impose
  conflicting confidentiality requirements (`client_credentials` needs a confidential client;
  `device_code`/interactive flows need a public one).

## JWT/JWKS validation pitfalls

- **Claim extraction before signature verification is normal, but know what runs on
  unverified data.** Many JWT libraries read `iss`/`aud`/other claims to decide *which* key to
  validate against before the signature check happens - meaning a self-crafted, unsigned token
  can still reach that lookup step. This is expected and not itself a vulnerability (the
  signature check still gates actual trust), but don't assume "we read a claim" means "that
  claim was verified" anywhere downstream of just that read.
- **A cached JWKS document can go stale relative to the issuer's actual key rotation**, causing
  a hard failure (`kid not found`) on a genuinely valid, correctly-signed token if the cache was
  populated before the issuer rotated in the key the token was signed with. The robust pattern:
  on a `kid` miss, bypass the cache once and force a fresh fetch before failing - a single,
  bounded retry, not unbounded refetching. Verify whether the JWT/JWKS library or auth system
  you're using actually does this before assuming key rotation is handled gracefully; many
  implementations only refresh on a fixed TTL and fail hard on a miss within that window.
- **An expiry/TTL value of `0` does not reliably mean "disabled" or "always fresh."** Check what
  the specific cache/library implementation actually does with `0` - some treat it as "cache
  forever," the opposite of the intuitive reading. Verify against the real implementation,
  don't infer from the value alone.
- **Validate both `iss` and `aud`, not just one.** An issuer check alone doesn't prevent a token
  minted for a different audience/integration from being replayed against this one if the
  audience isn't independently checked - both together are what pin a token to one specific
  intended recipient.

## OAuth2 grant-type security tradeoffs

- **`client_credentials`** - machine-to-machine, requires a confidential client (a stored
  secret), no user context, typically no refresh token.
- **Device code / authorization code (PKCE)** - human-in-the-loop, requires a public client (no
  stored secret on the client side, since a public client's "secret" would be visible to the
  user running it), supports longer-lived sessions via refresh tokens and SSO.
- **Token exchange (RFC 8693)** - lets one party present a token issued by one authority and
  receive a token for another, without either party ever holding the other's static credential.
  Useful for bridging an ambient/ephemeral identity (e.g. a CI platform's own short-lived OIDC
  token) into a different system's token format without minting a long-lived secret to do it -
  but confirm the receiving system actually implements external-issuer token exchange (not just
  interactive Identity-Provider brokering, which is a different, human-login-oriented feature
  that looks similar in an admin console but behaves completely differently for machine use).
- **Trusted/ambient-identity publishing** (e.g. a CI system's own OIDC token, consumed directly
  by the destination with no intermediate broker and no stored secret at all) is the strongest
  option when the destination can validate the source's issuer directly - genuinely secretless,
  not just short-lived. Confirm the destination can actually trust an *external* issuer
  (multi-issuer support), not only its own single configured identity provider, before assuming
  this path is available.

## Blast-radius-bounded credential sharing

When consolidating multiple capabilities onto one shared credential/client to reduce
management overhead (fewer secrets to rotate, fewer registrations to maintain):

- A shared credential means **one leak exposes every capability on it**, and **one rotation
  affects every consumer of it at once.** This is a real tradeoff against operational
  simplicity, not a free win.
- Bound sharing to one logical group of closely-related capabilities (e.g. all actions on one
  resource) - never merge unrelated resources onto one credential just because the underlying
  mechanism technically supports it.
- Treat sharing as the default *within* a bounded group, not an absolute rule: a specific
  higher-risk capability (e.g. a write/delete action next to a read-only sibling) can still
  warrant its own dedicated credential, so a compromised low-privilege credential can't also
  grant the higher-privilege action. Decide per-capability by weighing that capability's own
  blast radius against the overhead of splitting it out - not as a blanket policy in either
  direction.

## Supply-chain security

- Pin dependency versions, not ranges, for anything that reaches production - a range lets a
  future, unreviewed release in automatically.
- Prefer a package registry/publishing mechanism that supports ambient/ephemeral-identity
  publishing (ties to "Trusted/ambient-identity publishing" above) over a long-lived, manually
  rotated publish token where the registry supports it.
- Verify package integrity (hash pinning / lockfiles), not just version pinning - a version
  number alone doesn't guarantee the same bytes were fetched.

## Secret storage

- Use a keyring or an external secret vault whenever one is available, and read the secret into the
  process at the point of use.
- Never store a secret in an environment variable. Child processes inherit them, and any process
  that can read the parent's environment can read them too.
- Never pass a secret as a command-line argument. It is visible in the process list.
- Never write a secret to a shell profile or config file (`.bashrc`, PowerShell profile, `.env`
  committed or readable by tools). Coding agents and LLM tools can read those files.
- If the secret must sit on disk, use a file with restrictive permissions, mounted or read at the
  point of use. This is the last resort.

## Cryptography usage rules

- Never implement your own cryptographic primitives (hashing, encryption, signing) - use a
  vetted library's implementation, even for something that looks simple.
- Use `secrets`, not `random`, for anything security-sensitive (tokens, session IDs, keys) -
  `random` is not cryptographically secure and is predictable given enough output.
- Use `hmac.compare_digest` (or equivalent constant-time comparison) for comparing secret
  values (tokens, signatures, MACs) - a naive `==` comparison on strings can leak timing
  information about how many leading characters matched.

## Explicit threat-modeling

State plainly what a design does **not** protect against, not just what it does - a compromised
CI run can still act with that run's own legitimate permissions for the duration of its
short-lived token; a leaked long-lived secret still works until rotated, regardless of how
short-lived the tokens derived from it are. Documenting the real residual risk next to the
mitigation, rather than only describing the mitigation, keeps the design honest about what
problem it actually solves versus what it narrows but doesn't eliminate.
