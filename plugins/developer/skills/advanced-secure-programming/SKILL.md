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

## OIDC authentication and scopes

Reference points: OAuth 2.0 Security Best Current Practice (RFC 9700), JWT Best Current Practices
(RFC 8725), OAuth 2.0 PKCE (RFC 7636), JWT access token profile (RFC 9068), OpenID Connect Core 1.0
(section 3.1.3.7 for ID token validation), Resource Indicators (RFC 8707).

### Choosing a flow

- **Humans, web or native:** authorization code flow with PKCE (S256). Use a confidential client
  when the app has a backend that can keep a secret; a public client (SPA, native, CLI) gets no
  secret and relies on PKCE.
- **Services and jobs:** client credentials with a confidential client, or better, workload
  identity (federated credentials from the platform, such as a Kubernetes service account token or
  a CI OIDC token). No stored secret at all.
- **Do not use:** implicit flow, resource owner password credentials (ROPC), or plain
  authorization code without PKCE for public clients. RFC 9700 deprecates them.
- **Device flow:** only for input-constrained devices. Keep the user code short-lived.

### Discovery and configuration

- Load endpoints from `{issuer}/.well-known/openid-configuration`. Do not hard-code JWKS or token
  endpoints unless you pin them deliberately.
- Compare the `issuer` value in the discovery document with the configured issuer exactly. Watch
  for trailing slashes.
- Register exact redirect URIs. No wildcards, no open redirects, no path prefixes that an attacker
  can append to.
- Send `state` (CSRF) and `nonce` (ID token replay) on every authorization request, and check both
  on return.
- Use PAR (RFC 9126) when the authorization request carries sensitive parameters.

### Validating tokens

For an ID token (OIDC Core 3.1.3.7), check:

- Signature against the issuer's JWKS. Select the key by `kid`. Refresh JWKS on an unknown `kid`,
  but rate-limit that refresh.
- `iss` equals the configured issuer exactly.
- `aud` contains your client ID. For access tokens, `aud` is the resource server (RFC 8707).
- `exp` is in the future, with a small clock skew allowance (60 seconds is typical, not minutes).
- `iat` is not unreasonably old. `nbf` is in the past when present.
- `nonce` matches the one you sent, for the code flow.
- `azp` is your client ID when the token has more than one audience.

Algorithm rules (RFC 8725):

- Pin the allowed algorithms to the ones you expect (for example `RS256` or `ES256`). Never take
  `alg` from the token header to choose the verification method.
- Reject `alg: none`. Reject HMAC (`HS*`) when the issuer uses asymmetric keys, so a public key
  cannot be used as an HMAC secret.
- Use a JWT library that verifies signature and claims in one call. Do not decode first and verify
  later.
- Reject tokens with `typ` values you do not expect (RFC 9068 uses `at+jwt` for access tokens).

### Scopes and audience

- Request only the scopes the feature needs. Avoid `*`, `admin`, `full_access`, or "all scopes to be
  safe". Add a scope when a concrete need appears.
- Split scopes by privilege: read separate from write or delete, and service scopes separate from
  user scopes.
- Use one audience per resource server. A token meant for API A must be rejected by API B, even
  when the same issuer signed it. This blocks token replay across services.
- Check the scopes actually granted (the `scope` claim or the token response), not only the ones
  requested. Fail closed when a required scope is missing.
- Authorize on claims that matter (roles, groups, scopes) at the resource server, not only in the
  client UI.

### Claim and scope naming

- Treat a claim name as a contract between the issuer and each consumer, not as a free label. A
  generic name such as `groups` or `roles` can collide with claims from another provider. Document
  the agreed name in the register of the system that consumes it.
- Keep the scope name (the identifier the client asks for) separate from the claim name (the key in
  the token). They can differ. A scope name should carry its organisation, domain, type and purpose,
  so a reviewer can tell from the name alone what it grants.
- Separate scope types: a claim scope (decides what appears in the token), a permission scope (decides
  what a client may do on a resource) and an API scope (visible outside the organisation). Each type
  has its own review path.
- For identifiers that leave the organisation, prefer a URI under a domain you control over a URN with
  an unregistered namespace (RFC 8141). A URN namespace that nobody has registered can be claimed by
  someone else.
- Kubernetes OIDC: set `oidc-groups-prefix` so that groups from the identity provider cannot collide
  with built-in groups such as `system:`.

### Admin-level scopes

- A scope that grants administrative rights (for example `permission:admin`) is not allowed in a
  workload by default. Grant it only through a documented exception that names an owner, a request
  and an expiry date, and that lives in the scope register.
- Prefer deriving admin rights from a group or role in the claim, and keep the scope itself narrow.
  The claim then carries the level, and the scope only says which resource the level applies to.

### Token lifetime and storage

- Short access tokens (minutes). Refresh tokens are rotated on each use, with reuse detection that
  revokes the whole chain.
- Sender-constrain tokens where the platform supports it (DPoP, RFC 9449, or mTLS certificate
  binding) so a stolen bearer token alone is not enough.
- Revoke on logout, on password or MFA change, and on role or group removal. Revocation needs an
  introspection endpoint or short lifetimes; a self-contained JWT stays valid until `exp`.
- Keep tokens in memory or a secure store. Never in URLs, query strings, logs, or browser storage
  that scripts can read. A SPA should use a backend-for-frontend with an HttpOnly cookie where it
  can.

### Caveats

- `openid` in the scope is what makes a response an OIDC response. Without it you get an OAuth
  access token only, and no ID token to validate.
- `email` and other profile claims are only trustworthy if the issuer verifies them. Do not key
  accounts on `email` alone. Key on `(iss, sub)`.
- `sub` is unique per issuer, not globally. Never use it as a key across issuers without `iss`.
- Some IdPs add or rename claims, and "groups" or "roles" differ per vendor. Read the vendor docs
  and test with a real token.
- Multi-tenant issuers (for example a shared `common` endpoint) need an explicit tenant or issuer
  allowlist. Accepting any issuer that signs with a known key is not enough.
- A refresh token issued to a public client is a long-lived credential. Treat it like a secret.
- Clock skew, a stale JWKS cache, and a rotated key all look like "random" auth failures. Log the
  `kid` and the validation reason (without the token) to make them diagnosable.
- Admin consent or "grant to all users" settings can silently widen what an app gets. Review them.
- Do not treat the ID token as an API credential. It is for the client; send access tokens to APIs.
- Group paths in tokens: when a mapper emits group names, emit the full path (`full.path` in Keycloak).
  Otherwise two groups with the same last segment on different levels become indistinguishable.

### Standard checks

Run these before merging any auth change:

- [ ] Discovery document issuer matches the configured issuer exactly.
- [ ] PKCE S256 on every public client flow. No implicit or ROPC.
- [ ] Redirect URIs are exact matches.
- [ ] `state` and `nonce` are generated per request and verified on return.
- [ ] ID token: signature, `iss`, `aud`, `exp`, `nonce`, algorithm pinned.
- [ ] Access token: signature, `iss`, `aud` set to this resource server, `exp`, `scope` enforced.
- [ ] Negative tests: wrong `aud`, expired token, `alg: none`, wrong issuer, tampered signature,
      missing scope, reused refresh token. Each must be rejected.
- [ ] Scopes requested are the minimum for the feature; no wildcard or admin scope.
- [ ] Tokens are not logged, not in URLs, not in browser storage readable by scripts.
- [ ] Secrets for confidential clients come from a keyring or vault, not env vars (see Secret
      storage).
- [ ] Logout and revocation paths are tested, not just login.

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

## Shared client scopes and blast radius

When a claim definition (for example a group mapper) is shared by several clients through one
client scope, the blast-radius rule from the section above applies to the claim too:

- A change to the shared definition reaches every client that uses it at once. Review it as a change
  to all of them.
- Assigning the shared scope to a client also assigns its claim. Keep the list of assignments in the
  register, and treat an unexpected assignment as a finding.
- A per-client definition avoids that coupling but repeats the definition. Choose deliberately, and
  record the choice.

## Credential inventory

- Every client and every long-lived secret has an owner, a purpose and an expiry date. A credential
  missing one of these cannot be reviewed, and it should be removed or assigned before the next review.
- Identities that no longer have an owner or a review date are removed, not kept "in case".
- The inventory is the source for scope and client reviews. Without it, a review can only check what
  is configured, not whether it is still needed.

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

## Transport Layer Security (TLS) configuration

Source: NCSC "Transport Layer Security (TLS) Beveiligingsrichtlijnen 2026-12 versie 1.0" (Dutch).
Section numbers below refer to that document. Use it as the baseline. Check the NCSC site for newer
versions, because the guideline says it will be republished when a setting stops being safe.

Security levels used by the guideline: **Goed** (use), **Voldoende** (acceptable), **Uit te faseren**
(phase out, minimum 112-bit strength), **Onvoldoende** (never use). Prefer Goed. Use Voldoende only for
compatibility with older clients. Never use Onvoldoende.

- **Protocol versions** (3.2): use TLS 1.3 only (Goed). TLS 1.3 plus TLS 1.2 is Voldoende, for old
  clients. TLS 1.2 alone is Uit te faseren. TLS 1.1 and older, and SSL, are Onvoldoende.
- **Authentication** (3.3): X.509 certificates. Prefer ECDSA, using secp256r1, secp384r1 or
  secp521r1. Ed25519 and Ed448 are allowed for EdDSA. RSA needs at least 3072 bits (Voldoende).
  2048 to 3071 is Uit te faseren, and below 2048 is Onvoldoende. Prefer RSA-PSS over PKCS#1 v1.5.
  Avoid DSS, EXPORT, anonymous and NULL.
- **Key exchange** (3.4): use hybrid post-quantum ECDHE-MLKEM (Goed). X25519MLKEM768 is the
  recommended choice. SecP256r1MLKEM768 and SecP384r1MLKEM1024 are optional. Plain ECDHE with
  x25519, secp256r1 or secp384r1 is Voldoende. DHE is Uit te faseren, and only ffdhe3072 or
  larger is acceptable during phase-out. RSA key exchange, static DH and ECDH are Onvoldoende.
  Always use ephemeral keys, which give forward secrecy.
- **Bulk encryption** (3.5): AEAD only. Prefer AES-256-GCM or ChaCha20-Poly1305 (Goed). AES-128-GCM
  and AES-128-CCM are Voldoende. AES-CBC is Uit te faseren, and needs Encrypt-then-MAC. 3DES, RC4,
  DES, IDEA, SEED, CCM_8 variants and NULL are Onvoldoende. Avoid Camellia and ARIA unless
  interoperability requires them.
- **Hash functions** (3.6): SHA-384 or SHA-512 (Goed). SHA-256 is Voldoende. SHA-224 is Uit te
  faseren. SHA-1 and MD5 are Onvoldoende.
- **Settings that must be off** (3.7): 0-RTT early data (replay risk), TLS compression (CRIME),
  Truncated HMAC, TLS Heartbeat (Heartbleed), the Cookie extension, insecure renegotiation, and
  client-initiated renegotiation (DoS). TLS 1.2 with Extended Main Secret (RFC 9846) must be on.
- **Session resumption** (3.7.5): use TLS 1.3 session tickets. For TLS 1.2 tickets, protect and rotate
  the ticket key. Do not share it with third parties.
- **Certificate status**: use short-lived certificates. Staple OCSP when the CA supports it. Clients
  should prefer CRLs over OCSP without stapling, because plain OCSP leaks the visited site to the CA.
- **Record padding** (3.7.8): on TLS 1.2 only, when message length itself is sensitive.
- **Post-quantum** (4.4): harvest-now-decrypt-later is a real risk now. Enable hybrid ECDHE-MLKEM key
  exchange where your library supports it. Keep certificate and crypto choices agile, so the
  authentication side can move to ML-DSA once TLS standardises it.

Operational prerequisites (chapter 4), which a secure configuration does not replace:

- Use a current, well-maintained TLS library that implements RFC 9846 (Extended Main Secret) and RFC 5746
  (secure renegotiation). Keep it updated, and prefer the newest version.
- Use a CSPRNG for all randomness (section 4.2). Dual_EC_DRBG is known to be unsafe.
- Know what a TLS proxy or TLS-terminating CDN can see. Do not hand out private keys casually
  (section 4.3). Prefer keyless or proxy designs that keep keys in your control.
- Only enable the extensions you need. Extra code paths are an attack surface (section 4.1).

Profiles (chapter 5), as starting points:

- **Public web server**: TLS 1.2 and 1.3 both, because of old clients (Voldoende). TLS 1.3 ciphers
  as above, ECDHE and ECDHE-MLKEM key exchange, sessions with tickets, 0-RTT off, OCSP stapling if
  available.
- **Internal web server, where you control the clients**: TLS 1.3 only (Goed). Post-quantum key
  exchange on, 0-RTT off, session tickets on.
- **SMTP between mail servers**: TLS 1.2 and 1.3 both (Voldoende), because many mail servers still
  need TLS 1.2. Same cipher and key-exchange choices as the public web profile.

When you cannot meet these settings, document the reason and the phase-out date. Do not silently fall
back to Onvoldoende settings.
## Explicit threat-modeling

State plainly what a design does **not** protect against, not just what it does - a compromised
CI run can still act with that run's own legitimate permissions for the duration of its
short-lived token; a leaked long-lived secret still works until rotated, regardless of how
short-lived the tokens derived from it are. Documenting the real residual risk next to the
mitigation, rather than only describing the mitigation, keeps the design honest about what
problem it actually solves versus what it narrows but doesn't eliminate.
