---
name: production-readiness
description: 40-point production-readiness checklist and audit workflow for web, API and AI apps, covering CI/CD, tests, auth, secrets, rate limiting, backups, rollback, monitoring, SEO, accessibility, privacy, account flows and LLM safety. Use when preparing a launch or go-live, when asked "is this ready to ship", "what am I missing before production" or "pre-launch checklist", or when closing gaps such as missing alerting, untested restores or absent error states.
---

# Production Readiness

Audit an app before launch, or close the gaps an audit found. The 40 checks live in
[references/checklist.md](references/checklist.md); the report format is in
[templates/report.md](templates/report.md).

## Workflow

### 1. Profile the app

Read the README, manifests, CI config, infrastructure files and routes. Establish which traits
apply, because they decide which checks count:

| Trait | Signal |
|---|---|
| `web` | Serves pages to a browser |
| `public` | Pages meant to be found by search engines |
| `api` | Exposes HTTP, RPC or webhook endpoints |
| `data` | Stores persistent data |
| `accounts` | Users sign up or log in |
| `email` | Sends email |
| `llm` | Calls a language model |
| `paid` | Uses metered cloud or API services |

Checks marked `all` always count. Anything else counts only when the app has that trait.

### 2. Check

Read `references/checklist.md` and go through every check that applies. Give each one status:

| Status | Meaning |
|---|---|
| PASS | Done, and you have evidence |
| PARTIAL | Started, but the "Done when" condition is not met |
| FAIL | Missing or broken |
| NEEDS HUMAN | Cannot be verified from here; say exactly how to check it |
| N/A | The trait is absent; give the reason in a few words |

Do not turn NEEDS HUMAN into PASS because it is probably fine, or into FAIL because you could not
see it.

### 3. Rank

The checklist gives a default severity. Adjust it to the app and say why: missing rate limiting is
worse on a public endpoint that calls a paid model than on an internal tool.

- **Blocker**: could leak data, lose data, run up unbounded cost or break the law. Fix before launch.
- **High**: an outage or bug would go unnoticed or be hard to recover from. Fix before launch, or
  have a named owner accept the risk.
- **Medium**: hurts users or reach. Fix soon after launch.
- **Low**: polish.

### 4. Decide

- **NO-GO**: any Blocker is FAIL or PARTIAL.
- **GO WITH CONDITIONS**: no failed Blockers, but a Blocker is NEEDS HUMAN or a High is not PASS.
- **GO**: every applicable Blocker and High is PASS.

### 5. Report

Fill in `templates/report.md`. Show all 40 checks in the table so that nothing is dropped silently.

## Fixing gaps

Only when the user asks for changes:

1. Work in severity order, one check at a time.
2. Reuse the project's framework, CI system and vendors. Ask before adding a paid service.
3. Meet the "Done when" condition, then verify it by running something.
4. For steps outside the repository (DNS, consoles, key rotation, restores), write a short runbook
   for the user instead of doing them.
5. Update the status in the report.

A leaked key is fixed by **rotating it first**. Removing it from the code or the git history does
not make it safe again.

## Boundaries

- Never print secret values, including in commands whose output you show.
- Run active tests (load, rate limit, injection) only against local or staging targets.
- Privacy, terms and cookie checks find gaps; they are not legal advice.
- A PASS on the security checks is not a penetration test.
