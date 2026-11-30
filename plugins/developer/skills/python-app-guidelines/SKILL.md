---
name: python-app-guidelines
description: Python project structure guidance - src-layout, class placement, dependency injection, naming conventions, the Strategy pattern (ABC + registry) for interchangeable implementations, and Domain-Driven Design directory structure. Use when organizing a Python codebase, adding a new interchangeable implementation of something (auth methods, storage backends, notification channels, etc.), or deciding where a new module/class belongs.
---

# Python App Guidelines

## Purpose

Structural conventions for Python applications: where code lives, how to model multiple
interchangeable implementations of one concept, and how to keep a growing codebase navigable
as domains and strategies multiply.

## Src-layout

Put the actual package under `src/<package_name>/`, not at the repo root - prevents accidentally
importing an uninstalled, in-tree copy during development/testing.

```
my-project/
  src/
    my_package/
      __init__.py
  tests/
  pyproject.toml
```

## Domain-Driven Design directory structure

Organize by **domain/bounded context**, not by technical layer. A repo root with top-level
`models/`, `services/`, `controllers/` folders scales badly - every change to one domain touches
three unrelated folders. Instead, each domain is self-contained:

```
src/
  domains/
    <domain_name>/
      models.py              # domain entities/dataclasses for this domain only
      strategies/             # present only if the Strategy pattern applies (see below)
        base.py               # the ABC
        <implementation>.py   # one class per file
        registry.py           # STRATEGIES dict
      service.py / reconcile.py   # orchestration - calls the registry, never an if/elif chain
  shared/                     # generic clients/utilities used by more than one domain
```

Rules:
- A domain module depends on `shared/` only - never imports from another domain directly. If two
  domains need the same thing, that thing belongs in `shared/`, not copied into both.
- Adding a new capability within a domain means adding a new file in that domain's folder, not
  editing an unrelated domain's files.

## Design patterns: Gang of Four

"Gang of Four" (GoF) refers to Erich Gamma, Richard Helm, Ralph Johnson, and John Vlissides,
authors of *Design Patterns: Elements of Reusable Object-Oriented Software* (1994) - the book
that catalogued 23 object-oriented design patterns and gave them the standard names still used
today. Strategy (below) is one of them. Others worth recognizing when they genuinely fit:

- **Factory** - when *constructing* an object is complex enough (multiple steps, conditional
  setup, hidden dependencies) to deserve its own class/function, separate from the object's own
  `__init__`. Different from Strategy: Strategy picks between interchangeable *behaviors*;
  Factory picks between interchangeable ways to *build* something.
- **Observer** - when multiple parts of a system need to react to one event without the event
  source knowing about them in advance (e.g. a reconciler emitting "integration provisioned"
  that several unrelated listeners act on).
- **Singleton** - exactly one shared instance of something (e.g. a single `ResourceRegistry`
  instance per process). Use sparingly - a reference passed in via dependency injection is
  almost always preferable to a module-level singleton, since the latter is harder to swap in
  tests.
- **Adapter** - wrapping an external library/API's shape to match the interface your own code
  expects, without changing that external code - useful when a dependency doesn't match an ABC
  you've already defined for everything else.

Not every situation needs a named pattern - reach for one when it genuinely matches the
structure of the problem (see "The Strategy pattern" below for the one used most often in this
codebase), not as decoration.

## The Strategy pattern (ABC + registry)

Use this specifically when one task has **more than one real, interchangeable implementation**
(different auth methods, different storage backends, different notification channels). Do not
reach for it when there is exactly one implementation and no concrete second one to build against
- an ABC with a single subclass is overhead, not abstraction.

Required shape when it does apply:

1. **An abstract base class** that defines only the contract (method names + signatures) - no
   shared logic unless it is genuinely identical across every implementation.
2. **One concrete class per implementation**, each in its own file.
3. **A registry** (`STRATEGIES: dict[str, Base]`) mapping a config-provided name to an instance.
   The caller always does `STRATEGIES[name].method(...)` - never an `if`/`elif` chain over the
   name.
4. **A blocked/not-yet-working implementation still gets a real class** that raises
   `NotImplementedError` with the concrete reason - it must never simply be absent from the
   registry. Absence looks like an oversight; an explicit `NotImplementedError` documents a known,
   deliberate limitation in code, not just in a comment or changelog.
5. **No compatibility shim when converting existing `if`/`elif` code to this pattern** - replace
   it outright, unless a `grep` across the codebase first confirms multiple independent callers
   of the old function exist. Check before assuming either way.

### Example

```python
from abc import ABC, abstractmethod

class NotificationStrategy(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def send(self, message: str, recipient: str) -> None: ...


class EmailStrategy(NotificationStrategy):
    name = "email"
    def send(self, message: str, recipient: str) -> None:
        ...  # SMTP logic


class SlackStrategy(NotificationStrategy):
    name = "slack"
    def send(self, message: str, recipient: str) -> None:
        ...  # Slack webhook logic


class SmsStrategy(NotificationStrategy):
    name = "sms"
    def send(self, message: str, recipient: str) -> None:
        raise NotImplementedError("blocked: no SMS provider contract signed yet")


STRATEGIES: dict[str, NotificationStrategy] = {
    s.name: s for s in [EmailStrategy(), SlackStrategy(), SmsStrategy()]
}

# caller:
STRATEGIES[config.channel].send(message, recipient)
```

### Directory placement for a Strategy-pattern domain

```
src/
  domains/
    notifications/
      models.py                # e.g. NotificationRequest dataclass
      strategies/
        base.py                # NotificationStrategy(ABC)
        email.py                # EmailStrategy
        slack.py                # SlackStrategy
        sms.py                  # SmsStrategy -> NotImplementedError
        registry.py             # STRATEGIES = {...}
      service.py                # STRATEGIES[request.channel].send(...)
```

## Class placement

- One class per file when the class has any real behavior (not a bare dataclass with no
  methods) - makes it trivial to find and keeps diffs small when only one implementation
  changes.
- Pure data holders (`@dataclass`, `NamedTuple`, `TypedDict`) may share a `models.py` within
  their domain.
- Prefer `@dataclass(frozen=True)` over `TypedDict` when the shape needs validation at
  construction time (e.g. checking a field is a real UUID, or that a referenced default actually
  exists) - a `TypedDict` has no runtime checks, so a malformed value surfaces wherever it is
  first read, not where it was created.

## CLI structure

The CLI layer (argument parsing, flags, output formatting) is a thin adapter over domain logic
- it should never contain the actual work. A command function parses input, calls one domain
function/service, and formats the result; it does not itself talk to a database, mint a token,
or branch on business rules.

```
src/
  my_cli/
    __main__.py            # assembles the top-level group only - imports command groups, no
                            # command logic of its own, no @cli.command() bodies beyond
                            # trivial ones (e.g. --version)
    commands/
      auth.py               # @cli.group("auth") + its subcommands (login, get-token, ...)
      resources.py          # @cli.group("resources") + its subcommands (list, ...)
    domains/
      ...                   # the actual logic commands/auth.py calls into - same DDD structure
                            # as above, reusable by anything, not just the CLI
```

Signs a command has grown too large and needs to delegate to a domain function instead: it does
more than parse flags + call one thing + print the result; it has its own `if`/`elif` over a
business concept (that belongs in a Strategy registry a domain function calls); or the same
logic would need to be copied to support a second entry point (an API, a scheduled job) that
isn't the CLI.

Group related subcommands under a `@cli.group()` (e.g. `mycli auth login`, `mycli auth
get-token`) rather than a flat list of unrelated top-level commands once there are more than
~5-6 commands - mirrors the domain boundaries from the DDD structure above, so the CLI's shape
and the codebase's shape stay predictable from one another.

## Error handling

Each domain defines its own exception hierarchy, rooted in one base exception for that domain
(`class CiIntegrationError(Exception)`), not a grab-bag of bare `Exception`/`ValueError` raised
from anywhere. Specific failure modes get their own subclass (`AuthStrategyBlocked`,
`IntegrationNotFound`) so a caller can catch precisely what it knows how to handle.

```
src/
  domains/
    ci_integrations/
      errors.py    # CiIntegrationError, AuthStrategyBlocked(CiIntegrationError), ...
```

When to catch vs. let propagate:
- **Catch** at a boundary that can do something meaningful with the failure - retry, fall back,
  translate into a CLI exit code/user-facing message, or translate a lower-level library
  exception into this domain's own exception type so callers don't need to know which HTTP
  client or SDK raised it.
- **Let propagate** everywhere else, especially inside a domain's internal call chain - a
  function three layers deep catching and silently swallowing an error (or re-raising as a
  generic `Exception`, losing the original type) hides the real failure from whatever's actually
  equipped to handle it. A `Strategy.provision()` implementation that can't do its job should
  raise, not return `None`/`False` and leave the caller guessing why.
- A CLI command (see "CLI structure" above) is almost always the right place to catch a domain
  exception and turn it into a clean, user-facing error message + exit code - not the domain
  function itself.

## Configuration

Load environment variables/settings into one typed object per domain (or one shared one for
genuinely cross-domain config), not scattered `os.environ.get(...)` calls at the point of use.
Read the environment exactly once, at startup; everything downstream takes the resulting object
as a parameter (dependency injection, see below) rather than re-reading the environment itself.

```python
@dataclass(frozen=True)
class CiIntegrationSettings:
    keycloak_url: str
    keycloak_realm: str
    admin_secret_name: str

    @classmethod
    def from_env(cls) -> "CiIntegrationSettings":
        return cls(
            keycloak_url=os.environ["KEYCLOAK_URL"],
            keycloak_realm=os.environ.get("KEYCLOAK_REALM", "itlusions"),
            admin_secret_name=os.environ["CI_BOOTSTRAP_ADMIN_SECRET"],
        )
```

Benefits: a missing/malformed env var fails fast at startup with a clear error, not deep inside
some unrelated function at runtime; tests construct the settings object directly with fake
values instead of monkeypatching `os.environ`; every config value a domain actually uses is
visible in one place instead of discoverable only by grepping for `os.environ`.

## Testing structure

Tests live alongside the domain they test, mirroring `src/domains/` under `tests/`:

```
tests/
  domains/
    ci_integrations/
      test_strategies.py   # one test module per strategy, or one per concern
      test_reconcile.py
  shared/
    test_keycloak_admin_client.py
```

Mock at the `shared/` boundary - the external clients (`KeycloakAdminClient`, `ForgejoApiClient`,
an HTTP library) - not at arbitrary points inside a domain's own logic. A domain's internal
functions/classes (a `Strategy.provision()`, a registry lookup) should be exercised for real in
tests; only the actual network/filesystem/external-system call at the edge gets mocked. This
mirrors the "mock the externals, run the real logic" verification pattern already used when
testing a new `CIAuthStrategy` against a real or mocked Keycloak Admin API - fakes the boundary,
not the decision-making.

## Dependency injection

Pass dependencies (clients, config, other services) into `__init__`/function parameters rather
than importing and instantiating them inside a class/function body - keeps units testable in
isolation and makes a class's real dependencies visible at its boundary instead of buried inside
it.

## Naming conventions

- Module/package names: `snake_case`.
- Class names: `PascalCase`.
- A Strategy implementation's class name ends in the role it plays (`...Strategy`), its registry
  key is a short, stable, kebab-case or snake_case string distinct from the class name (e.g.
  `"github-oidc"` -> `GithubOidcStrategy`).
- Functions/variables: `snake_case`, no abbreviations that aren't immediately obvious in the
  domain.
