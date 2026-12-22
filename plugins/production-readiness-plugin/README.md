# Production Readiness Plugin

Checks whether an app is ready for real users, and helps close the gaps if it is not.

## Install

```
/plugin install production-readiness-plugin --marketplace ITlusions/ITL.Claude.PluginMarketplace
```

## Components

- **Agent `production-readiness-reviewer`**: audits a repository and returns a GO, GO WITH
  CONDITIONS or NO-GO report with evidence. Changes files only when asked to fix something.
- **Skill `production-readiness`**: the 40-point checklist, audit workflow and report template.
  Also usable without the agent.

## Usage

```
Use the production-readiness-reviewer agent to check if this app is ready to launch
Use the production-readiness-reviewer agent to fix the missing 404, empty and loading states
/production-readiness-plugin:production-readiness
```

## What it covers

| Group | Checks |
|---|---|
| Delivery and testing | CI/CD, unit, smoke and regression tests, staging, rollback, caching, README |
| Security | Auth on every endpoint, dependency audit, secrets, key rotation, rate limiting |
| Data and cost | Backups, tested restore, spend caps and billing alerts |
| Observability | Logging, error tracking, uptime, alerting, performance, analytics |
| LLM features | Evals, prompt injection, model fallback, token limits |
| User experience | Error, empty and loading states, devices, slow networks, accessibility, images, OG tags |
| Domain, email and discovery | Domain and SSL, SPF/DKIM/DMARC, SEO and AEO, email verification |
| Accounts and privacy | Password reset, account deletion, privacy policy and terms, cookie consent |

Checks that do not fit the app are marked N/A. Things a repository cannot show, such as DNS or a
restore test, are listed as manual checks.

## Limits

Not a penetration test and not legal advice. The agent does not deploy, rotate keys or run active
tests against production.
