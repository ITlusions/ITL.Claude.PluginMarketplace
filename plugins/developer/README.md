# Developer Plugin

Software development lifecycle toolkit with expertise in Git workflows, CI/CD pipelines, version management, testing strategies, Python code organization, and developer tooling.

## Components

### Agent: `developer`

A comprehensive development agent covering:

- **Git & Version Control**: GitFlow, branching strategies, tagging, merge strategies
- **Versioning & Release Management**: Semantic versioning, release workflows, hotfixes
- **CI/CD & Pipeline Automation**: Azure DevOps, GitHub Actions, build automation
- **Testing & QA**: Unit, integration, E2E testing, coverage analysis
- **Python Code Organization**: Using the `python-app-guidelines` skill (loads automatically)
- **Build & Dependency Management**: Package managers, versioning, vulnerability scanning
- **Development Workflows**: Code review, PRs, commit conventions, environment setup
- **Tooling & Command Line**: PowerShell, Bash, Git CLI, Docker

## Quick Start

```
@developer Help me set up GitFlow for my team
@developer Review my Python project structure
@developer Design a CI/CD pipeline for my Node.js app
```

## Skills

- **python-app-guidelines**: Automatically loaded when discussing Python code organization. Covers src-layout, DDD directory structure, the Strategy pattern (ABC + registry), class placement, CLI structure, error handling, configuration, testing structure, dependency injection, naming conventions, and basic secure-coding hygiene.
- **advanced-secure-programming**: Deeper, protocol/design-focused security guidance - OAuth2/OIDC/JWT token lifecycle and validation pitfalls, grant-type tradeoffs, blast-radius-bounded credential sharing, supply-chain security, cryptography usage rules, and explicit threat-modeling. Companion to `python-app-guidelines`' basic "Secure coding" section.

## Git Conventions

### Commit Messages
```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types**: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`

### Branch Naming
```
feature/<description>       # New features
bugfix/<description>        # Bug fixes
hotfix/<version>            # Production hotfixes
release/<version>           # Release branches
```

### Semantic Versioning
```
v<major>.<minor>.<patch>[-label.<buildId>]
```

## Tools & Technologies

- **Version Control**: Git, GitHub, Azure DevOps, GitLab
- **CI/CD**: Azure Pipelines, GitHub Actions, Jenkins, GitLab CI
- **Build Tools**: MSBuild, Gradle, Maven, npm/yarn, webpack
- **Testing**: Jest, pytest, xUnit, Mocha, Cypress, Selenium
- **Containers**: Docker, Docker Compose, Kubernetes
- **Scripting**: PowerShell, Bash, Python
- **Code Quality**: SonarQube, ESLint, Prettier, coverage tools
- **Package Management**: NuGet, npm, Maven Central, PyPI
- **Monitoring**: Application Insights, ELK Stack, Prometheus

## Version

**1.0.0** - Initial migration from ITL.Agents Developer custom agent

---

**Authored by**: Niels Weistra  
**Repository**: https://github.com/ITlusions/ITL.Claude.PluginMarketplace  
**License**: MIT
