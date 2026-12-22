# Production readiness: <app>

**Verdict: <GO | GO WITH CONDITIONS | NO-GO>** - <one-sentence reason>

- **Reviewed**: <commit or version>, <date>
- **Traits**: <web, public, api, data, accounts, email, llm, paid>
- **Assumptions**: <audience, region, hosting>
- **Score**: <n> PASS, <n> PARTIAL, <n> FAIL, <n> NEEDS HUMAN, <n> N/A (total 40)

## Fix before launch

Failed and partial Blockers first, then High.

1. **#<n> <check>** (<severity>, <status>)
   - Evidence: `<file:line>` or <command and result>
   - Risk: <what goes wrong for this app>
   - Fix: <concrete change>

## Check by hand

| # | Check | Severity | Where to look | Passes if |
|---|---|---|---|---|
| <n> | <check> | <severity> | <console, DNS, device> | <condition> |

## After launch

- **#<n> <check>** (<severity>): <fix in one line>

## Also found

<Serious bugs outside the 40 checks, with file and line. Leave out if there are none.>

## All checks

| # | Check | Status | Evidence or reason |
|---|---|---|---|
| 1 | CI/CD | <status> | <evidence> |
| ... | (all 40 rows) | | |

## Suggested next step

<The first one to three fixes to do, in order.>
