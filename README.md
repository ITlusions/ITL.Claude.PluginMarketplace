# ITL.Claude.PluginMarketplace

Private Claude Code plugin marketplace. Add each plugin as its own folder under `plugins/`,
register it in `.claude-plugin/marketplace.json`, and it's installable on any machine with:

```
/plugin marketplace add https://github.com/ITlusions/ITL.Claude.PluginMarketplace.git
/plugin install <plugin-name>@itl-claude-tools
```

Or locally, before pushing:

```
/plugin marketplace add ./ITL.Claude.PluginMarketplace
/plugin install <plugin-name>@itl-claude-tools
```

## Plugins (10)

| Plugin | Agent(s) | Description |
|---|---|---|
| **[`nexustrade-plugin`](plugins/nexustrade-plugin)** | `nexustrade`, `nexustrade-analyst`, `nexustrade-portfolio`, `nexustrade-risk` | Quantitative trading analysis — 7-step technical/fundamental analysis, position sizing, risk/reward validation, adversarial risk review. Skills: `nexustrade` (methodology + Jupyter calculator notebooks), `nexustrade-cli` (read-only monitoring CLI: ladder and price alerts, gainers screen, signal journal, performance rank; the CLI package is installed separately). Commands: `/analyze`, `/position`, `/size`, `/compare`, `/watchlist`, `/journal`. |
| **[`developer`](plugins/developer)** | `developer` | Software development lifecycle toolkit — Git workflows, CI/CD pipelines, version management, testing strategies, Python code organization, build automation, deployment setup. |
| **[`itl-cloud-architect`](plugins/itl-cloud-architect)** | `cloud-architect` | Enterprise-grade cloud control plane architecture advisor. Specializes in TOGAF 9.2 frameworks, microservices governance, resource provider patterns, cloud-native platform engineering, and the ITL Control Plane architecture. |
| **[`amalia-security-engineer`](plugins/amalia-security-engineer)** | `amalia-security-engineer` | Automated security vulnerability scanner — SAST code scanning, attack surface mapping, binary hardening analysis, memory safety scanning, exploitability assessment, ROP chain analysis, threat intelligence via Amalia CLI. Covers Python, JavaScript, C/C++. Full OWASP Top 10 & CWE Top 25 mapping. |
| **[`hello-plugin`](plugins/hello-plugin)** | *(none)* | Minimal example plugin (one skill, no agents) — exists to prove the pipeline scales to multiple plugins with zero pipeline changes. |
| **[`togaf-plugin`](plugins/togaf-plugin)** | `togaf-architect` | TOGAF 9.2-aligned enterprise architecture advisor, ported from ITL.Agents. Architecture reviews, ADRs, governance frameworks, TOGAF phase guidance for multi-cloud, provider-pattern platforms. |
| **[`togaf10-plugin`](plugins/togaf10-plugin)** | `togaf10-architect` | Domain-agnostic TOGAF® Standard, 10th Edition enterprise architect. Full ADM deliverable checklist and 13 starter templates (Architecture Vision, gap analysis, migration roadmap, compliance assessment, ADRs, etc.). Skill: `togaf10`. |
| **[`docs-structure-plugin`](plugins/docs-structure-plugin)** | *(none)* | Consolidates a project's scattered Markdown docs into docs/ and renames them with a numbered x.y-title.md scheme that encodes reading order, rewriting every cross-reference to match. Skill: `restructure-docs`. |
| **[`security-labs-plugin`](plugins/security-labs-plugin)** | *(none)* | Educational exploit-development lab skills for self-built Linux binaries. `x86-ret2win-lab`: 32-bit stack overflow walkthrough (GDB-PEDA, cyclic pattern, EIP control). `x64-modern-stack-lab`: x86-64 track with checksec triage, NX/ret2libc, canaries, PIE/ASLR leaks and CET awareness. |
| **[`production-readiness-plugin`](plugins/production-readiness-plugin)** | `production-readiness-reviewer` | Pre-launch review for web, API and AI apps — 40-point checklist (delivery, security, backups, observability, LLM safety, UX, email/SEO, privacy) with an evidence-backed go/no-go report, and fixes on request. Skill: `production-readiness`. |

## Adding a new plugin

```
plugins/<plugin-name>/
├── .claude-plugin/
│   └── plugin.json      # name, description, version, author, repository, license
├── agents/               # optional: *.md subagent definitions
├── skills/               # optional: <skill-name>/SKILL.md + supporting files
├── hooks/                # optional
└── ...                   # mcp, lsp, output-style, etc. as needed
```

Then add an entry to the root `.claude-plugin/marketplace.json`:

```json
{
  "name": "<plugin-name>",
  "source": "./plugins/<plugin-name>",
  "description": "..."
}
```

Validate before committing:

```
claude plugin validate --strict plugins/<plugin-name>
claude plugin validate --strict .
```

Set an initial `"version": "1.0.0"` in the new plugin's `plugin.json` — that's its one-time
manual baseline. From then on the CI pipeline (see below) computes and bumps the version itself
on every commit that touches the plugin's directory; don't hand-edit `version` after that.
After the pipeline tags a new version, run `/plugin marketplace update itl-claude-tools` on other
machines to pick up the change.

## CI/CD

One pipeline, `.github/workflows/pipeline.yml`, agnostic to which plugins exist — it discovers
every `plugins/*/` with a `plugin.json` at runtime, so **adding a new plugin needs zero pipeline
changes**: just add the directory and it's automatically validated, versioned, and released.
`ci`/`ci-marketplace` and `publish` are thin `uses:` wrappers around reusable templates
centralized in [ITlusions/ITL.Github](https://github.com/ITlusions/ITL.Github) — the same
`ci` + `publish` shape used across ITLusions repos (e.g. `ITL.Braincell.SDK/pipeline.yml`).

| Job | Calls | Does |
|---|---|---|
| `discover` | *(local)* | finds every `plugins/*/` with a `plugin.json`, outputs the list |
| `ci-marketplace` | `_reusable-claude-plugins-ci.yml`, path `.` | validates `marketplace.json` |
| `ci` | `_reusable-claude-plugins-ci.yml` (matrix over discovered plugins) | `claude plugin validate --strict` per plugin |
| `publish` | `_reusable-claude-plugins-publish.yml` (matrix over discovered plugins, `master` pushes only) | per plugin: compute next semver from conventional commits touching its directory, bump `plugin.json`, commit, tag via `claude plugin tag`, then zip + publish a GitHub Release — idempotent, safe to run on every push |

**The pipeline owns `version` in every `plugin.json` — don't hand-edit it.** A plugin with no tag
yet keeps whatever version is currently committed as its v1 baseline; every bump after that is
pipeline-owned.

**Adding a new plugin**: create `plugins/<name>/.claude-plugin/plugin.json` (+ `agents/`/`skills/`
as needed), add its entry to the root `marketplace.json`, commit. `discover` picks it up
automatically — no `pipeline.yml` edits.

**To ship a new version**: just commit changes under `plugins/<name>/` to `master` using a
[conventional commit](https://www.conventionalcommits.org/) prefix, and push:

| Commit message touches the plugin dir | Bump |
|---|---|
| `feat!: ...` or contains a `BREAKING CHANGE` footer | major |
| `feat: ...` / `feat(scope): ...` | minor |
| anything else (`fix:`, `chore:`, `docs:`, no changes) | patch (or skipped if nothing changed) |

No manual `git tag`, `gh release`, or `plugin.json` edits needed — the pipeline computes the
version, bumps it, tags it, and releases it in one run. A plugin with no tag yet keeps whatever
version is currently committed as its v1 baseline; every bump after that is pipeline-owned.

Release zip URLs (`https://github.com/ITlusions/ITL.Claude.PluginMarketplace/releases/download/...`)
are usable directly with `claude --plugin-url <url>` for one-off session loads, in addition to the
normal `/plugin marketplace add` + `/plugin install` flow via the git HTTPS URL.

## Notes

- Plugin content is bundled into `~/.claude/plugins/cache/` on install — don't reference files
  outside the plugin directory with `../`, and keep paths inside `SKILL.md`/agent files relative,
  not absolute machine-specific paths.
- Private repo works fine as a marketplace source; Claude Code uses your normal git credentials.
