# Contributing

Thanks for helping. For anything larger than a small fix, please open an issue first.

## Setup

Install [Git](https://git-scm.com) and [uv](https://docs.astral.sh/uv/), then run:

```sh
uv sync
uv run habitboard --demo
```

The board is at <http://127.0.0.1:8080>. The front end is plain JavaScript and CSS with no build step,
so reload the page to see changes to files in `src/habitboard/web/static/`.

## Checks

CI runs these on every pull request:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

CI also runs `shellcheck` on the shell scripts, and tests in a real browser. To run those, you need
Chrome, or Edge with `HABITBOARD_TEST_BROWSER=msedge`:

```sh
uv run pytest -m browser
```

`tests/install/test_install.sh` installs, upgrades and removes the server for real, so it only runs in
CI.

## Guidelines

- Keep business logic in `core/`, pure and unit-tested. See [the architecture](docs/architecture.md).
- Put text people see in `web/static/i18n/en.json`, not in the code.
- Keep dependencies few. Explain any new one in the pull request, and check that its license is
  compatible with MIT.
- Use [Conventional Commits](https://www.conventionalcommits.org), for example
  `feat: add weekly schedules` or `fix: count late taps for the right day`.
- Add user-visible changes to `CHANGELOG.md` under "Unreleased".
- Never commit real household data, hostnames, or secrets. Use made-up names in tests and
  screenshots.

By contributing, you agree that your work is licensed under the [MIT License](LICENSE) and that you
will follow the [Code of Conduct](CODE_OF_CONDUCT.md).
