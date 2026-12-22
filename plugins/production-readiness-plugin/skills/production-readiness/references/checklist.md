# Production-readiness checklist

40 checks in 8 groups. **Applies** uses the traits from `SKILL.md`. Several traits mean any of them.

## Contents

- [A. Delivery and testing](#a-delivery-and-testing) (1-8)
- [B. Security](#b-security) (9-13)
- [C. Data and cost](#c-data-and-cost) (14-16)
- [D. Observability](#d-observability) (17-22)
- [E. LLM features](#e-llm-features) (23-26)
- [F. User experience](#f-user-experience) (27-32)
- [G. Domain, email and discovery](#g-domain-email-and-discovery) (33-36)
- [H. Accounts and privacy](#h-accounts-and-privacy) (37-40)

## A. Delivery and testing

| # | Check | Applies | Severity | How to check | Done when |
|---|---|---|---|---|---|
| 1 | CI/CD | all | High | Read the pipeline config; look at recent runs if you can | Every change is built and tested automatically, a failure blocks the merge, and deploys are scripted |
| 2 | Unit tests | all | High | Find and run the test suite | Core business logic is covered and the suite passes in CI |
| 3 | Smoke tests | all | High | Look for a post-deploy step that calls the running app | The main user path is checked after each deploy and a failure is visible |
| 4 | Regression tests | all | Medium | Compare recent bug-fix commits with test changes | Fixed bugs get a test that failed before the fix |
| 5 | Staging environment | all | High | Look for a second environment in deploy config | Changes run in a production-like environment with its own data and secrets first |
| 6 | Rollback plan | all | High | Look for a runbook, versioned artifacts, migration strategy | Written steps return to the last good version, have been tried once, and cover database migrations |
| 7 | Caching | web, api | Medium | Inspect cache headers, CDN and server cache config | Static assets are hashed and long-lived; personal responses are never in a shared cache |
| 8 | README | all | Medium | Follow it from a clean checkout | A newcomer can run, test, configure and deploy the app from it |

## B. Security

| # | Check | Applies | Severity | How to check | Done when |
|---|---|---|---|---|---|
| 9 | Auth on every endpoint | api, accounts | Blocker | List **all** routes, including webhooks, admin, server actions and internal ones; trace each to its check | Each route is protected or public on purpose, object ownership is checked on the server, and webhooks verify signatures |
| 10 | Dependency audit | all | High | Run the ecosystem's tool: `npm audit`, `pip-audit`, `cargo audit`, `govulncheck ./...`, `dotnet list package --vulnerable` | No known exploitable critical or high issues, a lockfile is committed, and the audit recurs |
| 11 | Secrets out of the repo | all | Blocker | Scan files **and history** with `gitleaks` in redact mode or similar; check `.gitignore` and client bundles | No live credential in code, history, images or browser code; secrets come from a store or the environment |
| 12 | Leaked keys rotated | all | Blocker | For every hit in check 11, ask whether the key was revoked | Each exposed key is revoked at the provider and replaced. N/A when no leak was found |
| 13 | Rate limiting | api, accounts, llm | High | Look for middleware or gateway limits on login, reset, sign-up and costly endpoints | Limits work across all instances, return 429, and are strictest on auth and paid calls |

## C. Data and cost

| # | Check | Applies | Severity | How to check | Done when |
|---|---|---|---|---|---|
| 14 | Database backups | data | Blocker | Look in infrastructure code; otherwise NEEDS HUMAN | Backups are automatic, encrypted, retained for a set period and kept apart from the database |
| 15 | Restore tested | data | Blocker | Ask for the date and duration of the last restore | A backup was restored into a separate environment, the data was checked, and the time taken is known |
| 16 | Spend caps and billing alerts | paid, llm | High | Look for budgets in infrastructure code; otherwise NEEDS HUMAN | Budget alerts reach a person, and hard caps are set where the provider has them. An alert alone does not stop spend |

## D. Observability

| # | Check | Applies | Severity | How to check | Done when |
|---|---|---|---|---|---|
| 17 | Logging | all | High | Read the logger setup and some call sites | Logs are structured, have a request ID, are kept centrally, and hold no secrets or needless personal data |
| 18 | Error tracking | all | High | Check that the SDK is initialised on client **and** server | Unhandled errors arrive with a release and readable stack trace |
| 19 | Uptime monitoring | web, api | High | Look for a health endpoint and an external check | A monitor outside your own hosting checks the app, including a key dependency |
| 20 | Alerting | all | High | Find alert rules and where they are sent | Downtime and error spikes reach a named person, and a test alert arrived |
| 21 | Performance monitoring | web, api | Medium | Look for APM, tracing or Web Vitals reporting | Latency percentiles are tracked per route; pages report LCP, INP and CLS from real users |
| 22 | Analytics | web | Medium | Find event calls and what they send | A few events answer whether people reach the core value; no personal data is sent without a lawful basis |

## E. LLM features

| # | Check | Applies | Severity | How to check | Done when |
|---|---|---|---|---|---|
| 23 | Evals | llm | High | Look for a dataset with a scoring script | Representative and difficult cases are scored, and prompt or model changes are compared with a baseline |
| 24 | Prompt injection | llm | Blocker | Trace untrusted text (users, files, web, email) to the prompt and to tools; test on staging | Injected text cannot reach other users' data or trigger a sensitive action; permissions are enforced in code, not in the prompt |
| 25 | Model API fallback | llm | High | Read the client: timeouts, retries, error branch | Timeouts and limited retries with backoff exist, and an outage gives a fallback model or a clear degraded state |
| 26 | Token limits and context overflow | llm | High | Follow long inputs and long chats; check handling of the stop reason | Input is measured and trimmed or summarised on purpose, output is capped, and cut-off output is detected |

## F. User experience

| # | Check | Applies | Severity | How to check | Done when |
|---|---|---|---|---|---|
| 27 | 404, 500, empty and loading states | web | Medium | Find error pages; read data-fetching components | All four exist, offer a next step, use correct status codes and show no stack traces |
| 28 | Multiple devices | web | Medium | Test at about 360, 768 and 1280 px and in more than one browser engine | The main path works on a real phone as well as a desktop |
| 29 | Slow networks | web | Medium | Throttle to slow 4G and offline on the main path | Pages stay usable, requests time out with a retry, and a double submit does no harm |
| 30 | Accessibility | web | High | Run axe or Lighthouse, then use the main path by keyboard only | Meets WCAG 2.2 AA on the main path: keyboard, visible focus, labels, contrast. Automated tools find only part of the problems |
| 31 | Image optimisation | web | Low | List large images; check formats, dimensions and lazy loading | Images are sized for their use, in a modern format, with width and height set; the main image is not lazy-loaded |
| 32 | OG images and favicon | web | Low | Inspect the rendered `<head>` | A shared link shows a title, description and image with an absolute URL, and the favicon loads |

## G. Domain, email and discovery

| # | Check | Applies | Severity | How to check | Done when |
|---|---|---|---|---|---|
| 33 | Custom domain and SSL | web, api | High | Request the domain over HTTP and HTTPS | HTTPS is enforced, certificates renew automatically, and `www` and apex lead to one address |
| 34 | Email auth (SPF, DKIM, DMARC) | email | High | `dig +short TXT <domain>` and `dig +short TXT _dmarc.<domain>`; the DKIM selector comes from the mail provider | One SPF record, DKIM signing for each sender, and DMARC with reports, moving towards `quarantine` or `reject` |
| 35 | SEO and AEO | public | Medium | Fetch `/robots.txt` and `/sitemap.xml`; validate the structured data | Public pages are indexable, staging is not, canonical URLs are set, JSON-LD matches the visible content, and content is readable without JavaScript |
| 36 | Email verification works | accounts | High | Sign up on staging with a real mailbox | The link arrives, expires, works once, can be resent, and unverified users are limited |

## H. Accounts and privacy

| # | Check | Applies | Severity | How to check | Done when |
|---|---|---|---|---|---|
| 37 | Password reset works | accounts | High | Run the flow on staging; read the token code | Tokens are random, short-lived and single-use, sessions end after a reset, and the response does not reveal whether an account exists |
| 38 | Account and data deletion | accounts | Blocker | Find the delete flow and follow the data to files, analytics and third parties | Users can delete their account and data, what is kept is documented, and backups expire |
| 39 | Privacy policy and terms | web, accounts | Blocker | Find the pages; compare them with the data and vendors in the code | Both are linked from every page and sign-up, and the policy matches the real data use and processors |
| 40 | Cookie consent | web | High | Load the site in a clean profile and list cookies and trackers before any choice | Non-essential cookies and trackers wait for consent, and refusing is as easy as accepting. N/A if only essential storage is used |

Notes:

- No passwords (SSO or passkeys only): check 37 becomes account recovery. Keep it applicable.
- Laws differ per country. For checks 38-40, name the assumed region (for example EU/GDPR) in the
  report.
