# Contributing

Thanks for helping. For anything larger than a small fix, please open an issue first.

## Setup

Install [Git](https://git-scm.com) and [uv](https://docs.astral.sh/uv/), then run:

```sh
uv sync
uv run habitboard
```

The server listens on <http://127.0.0.1:8080>. Try `/api/v1/health`.

## Checks

CI runs these on every pull request:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

CI also runs `shellcheck` on the shell scripts.

## Guidelines

- Keep business logic in `core/`, pure and unit-tested. See [the architecture](docs/architecture.md).
- Keep dependencies few. Explain any new one in the pull request, and check that its license is
  compatible with MIT.
- Use [Conventional Commits](https://www.conventionalcommits.org), for example
  `feat: add weekly schedules` or `fix: count late taps for the right day`.
- Add user-visible changes to `CHANGELOG.md` under "Unreleased".
- Never commit real household data, hostnames, or secrets. Use made-up names in tests and
  screenshots.

By contributing, you agree that your work is licensed under the [MIT License](LICENSE) and that you
will follow the [Code of Conduct](CODE_OF_CONDUCT.md).
