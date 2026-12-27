# Contributing

## Setup

The exact steps are task 1 of the [build plan](docs/plans/2026-12-27-sarah-mvp-plan.md). In short: a virtualenv created with `--system-site-packages` (SARAH uses the system's `gi` library), then the pinned requirements.

## Working on a change

1. Check the change fits the [requirements](docs/PRD.md). If it widens them, agree that first.
2. Write a failing test, make it pass.
3. Run `pytest`.
4. Update documents the change affects, and [CHANGELOG.md](CHANGELOG.md).
5. Commit.

## Commit messages

`type: short summary`, where type is `feat`, `fix`, `test`, `docs` or `chore`.

## Recording decisions

Add a row to [docs/DECISIONS.md](docs/DECISIONS.md): what was chosen, what was rejected, and why.

## Rules that always apply

[SECURITY.md](SECURITY.md) and the "Never" list in [AGENTS.md](AGENTS.md).
