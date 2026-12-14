---
name: cli-design
description: How to build a command-line tool well - command structure, arguments and flags, output for humans and machines, exit codes, errors, configuration, secrets, help and completion, packaging, and testing. Use when designing or reviewing a CLI, adding a subcommand or flag, or deciding how a CLI should read input, print results, or fail.
---

# CLI Design

## Purpose

Guidance for command-line tools that people and scripts both use. The goal: predictable commands,
output that is easy to read and to pipe, failures that are clear and have the right exit code, and
no secrets leaking through arguments or logs.

## Project structure

Separate three things: parsing the command line, doing the work, and printing or storing results.
Keep the parser thin, so the logic can be tested without running a process.

```
src/<tool>/
  __main__.py        # python -m <tool>; calls cli.main()
  cli.py             # builds the parser, dispatches to commands, returns the exit code
  commands/          # one module per noun or command group; parse args, call services, format output
    cluster.py
    config.py
  services/          # the work: no argparse, no print, no sys.exit
  output.py          # table, json and quiet renderers; the only place that writes results
  errors.py          # exception types with exit codes and user-facing messages
  config.py          # load and merge config sources, in precedence order
  secrets.py         # keyring or vault access; the only place that reads secrets
tests/
  unit/              # services and parsing, no subprocess
  cli/               # run the entry point, check stdout, stderr and exit code
```

- The entry point is a thin `main(argv: list[str] | None = None) -> int`. `__main__` calls it and
  passes the result to `sys.exit`. Tests call `main([...])` directly.
- Services take plain values and return plain results or raise typed errors. They do not read
  `sys.argv`, print, or read the environment. Inject the config and the clients as arguments.
- `commands/` handles the translation: argument values in, service call, result to `output.py`.
- Map exceptions to exit codes in one place (`cli.py` or `errors.py`), not in each command.
- Put the package under `src/` (src-layout), so tests run against the installed package, not the
  working directory.
- Expose the commands through `[project.scripts]` in `pyproject.toml`. One script name, matching the
  tool name.
- Keep modules small. When a command module grows past one screen of logic, move the logic into
  `services/` and leave the command module as translation only.

## Command structure

- Use `tool <noun> <verb>` or `tool <verb> <noun>` consistently across the whole tool. Pick one and
  keep it. `tool cluster create`, `tool cluster delete`, `tool cluster list`.
- One command does one thing. Split a command when its flags switch between unrelated modes.
- Keep verbs the same across nouns (`list`, `get`, `create`, `delete`, `update`). Do not mix
  `remove` and `delete` for the same action.
- Name subcommands in lowercase kebab-case. Name flags in lowercase kebab-case with long and short
  forms only for common options (`--output`, `-o`).
- Do not add a command for something a flag already does, or a flag for something a subcommand
  already does.
- Avoid abbreviations that are not obvious. Prefer `--dry-run` over `--dr`.

## Arguments and flags

- Positional arguments for the one thing the command is about (a file, a resource name). Flags for
  everything optional or modifying.
- Every flag has a default that is safe. A destructive action defaults to a dry run or asks for
  confirmation, and `--yes` or `--force` turns the prompt off.
- Boolean flags are `--flag` and `--no-flag`. Do not require `--flag=true`.
- Accept the same flag name in every command that needs the same meaning (`--namespace` everywhere,
  not `--ns` in one place and `--namespace` in another).
- Validate arguments before doing any work. Fail with the exact bad value and the allowed values.
- Repeatable options use repeated flags (`--tag a --tag b`), not comma-separated values, unless the
  list is a single known format.
- Read from stdin when the input is `-` or when a pipe is used, so the tool composes with other
  tools.

## Secrets

- Never take a secret as a positional argument or flag value. It ends up in shell history and in the
  process list.
- Read secrets from a keyring or secret vault first. Accept a file path for a secret (`--token-file`)
  or stdin as the fallback. Do not accept the secret value in an environment variable as the
  primary path.
- Do not print secrets, including in `--verbose` or debug output. Redact tokens in error messages.
- Do not write secrets to config files in plain text. Store a reference (a keyring key name or a
  vault path) instead.

## Output

- Write the result to stdout and diagnostics, progress and warnings to stderr. Scripts pipe stdout;
  they must not get progress text mixed into the data.
- Default to human-readable output for a terminal (aligned columns, short summaries). Detect a
  non-terminal with `isatty` and keep the output plain.
- Offer `--output json` (or `-o json`) for machine use. Keep JSON keys stable across versions.
  Field names are part of the interface.
- Use a `--quiet` flag to print only the essential result, and `--verbose` for extra detail on
  stderr.
- Do not use colour as the only signal. Respect `NO_COLOR` and disable colour when stdout is not a
  terminal.
- Print a success message only when something actually happened. Idempotent commands say so
  ("already exists").

## Exit codes

- `0` for success. A non-zero code for any failure.
- Use distinct codes for distinct classes of failure when scripts need to react to them: usage error
  (2 is common), not found, permission denied, remote or network failure. Document the table in the
  help or the docs.
- A command that finds nothing to do is still a success, unless the user asked for a check (then
  use a documented non-zero code).
- Never exit 0 after a partial failure. Report it and exit non-zero.

## Errors

- Say what failed, why, and what to do next, in one or two lines. Example: "cannot reach the API at
  https://... (connection refused). Check the --endpoint value or your VPN."
- Do not dump a stack trace for an expected error. Show the trace only with a debug flag.
- Do not repeat the same error on every retry line. Show the final failure with the attempt count.
- Put the failing value in the message, but never a secret.
- Keep messages stable enough that people can search for them.

## Configuration

- Precedence, highest first: command-line flag, environment variable (non-secret settings only),
  project config file, user config file, built-in default. Document it and apply it the same way for
  every command.
- Use a standard location: `$XDG_CONFIG_HOME/<tool>/config.toml` on Linux, the platform's app-config
  directory elsewhere. Do not write to the current directory unless the project is the config.
- Keep config files small and versioned. Add a `version` key from day one.
- Show the effective config with a `config show` command. Mark which source each value came from
  when it helps debugging.

## Help and discovery

- `--help` on every command and subcommand, generated from the same definitions the parser uses so
  the help cannot drift. Include one example per command.
- `--version` prints the version and nothing else on stdout.
- Shell completion for bash, zsh and PowerShell where the framework supports it. Completion must not
  run the command or touch the network.
- A short top-level help lists the common commands. Do not print every flag at the top level.

## Interactive prompts

- Prompt only when stdin is a terminal. In a script or CI, a missing required value is an error
  with a flag name to pass, not a hang.
- Confirm destructive actions by typing the resource name for high-impact deletes, not a plain
  `y/n`.
- Never echo a password prompt.

## Long-running work

- Show progress for anything longer than a few seconds, on stderr, and only when stderr is a
  terminal.
- Make operations cancellable with Ctrl+C. Clean up temp files and leave no half-written state. Use
  a write-then-rename pattern for files.
- Make retries explicit and bounded. Print the retry only in verbose mode.

## Packaging and release

- One binary or one entry point. Publish the version, a checksum and the changelog with each release.
- Keep runtime dependencies few. A CLI that needs a long install is less likely to be used.
- Support the platforms people actually run. Test the install on each one.
- Pin the version of the CLI that CI uses, and print it in the CI log.

## Testing

- Test the command layer with the parser and a fake backend: argument parsing, validation, exit
  codes, and output format for both human and JSON modes.
- Golden-test the help text and the JSON output. A change to either is an interface change and
  needs a deliberate update.
- Test the negative paths: missing argument, bad value, no permission, network down, partial
  failure, Ctrl+C during a long operation.
- Run the CLI end to end in CI with a disposable environment, not against production.
- Check the exit code and stderr in tests, not only stdout.

## Checklist

- [ ] One naming pattern for all commands and flags.
- [ ] Destructive actions have a dry run or a confirmation, and a non-interactive override.
- [ ] No secret in arguments, env vars, or logs. Keyring or vault first.
- [ ] Results on stdout, diagnostics on stderr, `--output json` for scripts.
- [ ] Documented exit codes; no exit 0 after partial failure.
- [ ] Errors say what failed, why, and what to do next.
- [ ] Config precedence documented and consistent across commands.
- [ ] Help, version and completion generated from the same definitions as the parser.
- [ ] Golden tests for help and JSON output; negative-path tests in place.
