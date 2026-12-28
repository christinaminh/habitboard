# Habitboard

A self-hosted household habit board. Touchscreens in different rooms show the same board, anyone
can tap a habit to mark it done, and every screen updates right away. Shared habits are ones everyone
does themselves, each with their own check mark.

> **Status: early development.** It works, and can be
> [installed from a copy of the repository](docs/installation.md). The first release will be v0.1.0.

## Try the demo

With [uv](https://docs.astral.sh/uv/) installed, run this in a copy of the repository:

```sh
uv run habitboard --demo
```

Then open <http://127.0.0.1:8080>. The household is made up, and changes are lost when you stop it.

## Install

See [installing the server](docs/installation.md), [backups](docs/backups.md) and
[screens and kiosks](docs/screens.md). The server runs on a Raspberry
Pi or another Linux computer at home, without root, and starts by itself.

## Goals

- **Private and local.** One install per household on your own network. No cloud, accounts,
  telemetry, or internet calls while it runs.
- **For the whole household.** Personal and shared habits, streaks, history, and one-tap switching
  between people.
- **Kind to habits.** Follows the order of the day, forgives a missed day, and suggests better times.
  See [the evidence behind it](docs/motivation.md).
- **Any screen.** Raspberry Pi kiosks, wall tablets, phones, and desktop browsers.
- **On its own or built in.** Runs by itself, or [inside a home screen or dashboard](docs/embedding.md).
- **Light.** The server is designed to share a Raspberry Pi 4 or 5 with other services.
- **Open.** A documented REST API and a [versioned JSON export](docs/export-format.md).

## Planned hardware support

- **Server:** 64-bit Linux, tested on Raspberry Pi OS (arm64) and Debian or Ubuntu (x86_64).
- **Displays:** any device with a modern browser.

## Security

Anyone on your home network can use the board. That is by design, so marking a habit takes one tap.
**Do not expose Habitboard to the internet.** For access away from home, use a VPN such as
WireGuard or Tailscale. See [SECURITY.md](SECURITY.md) to report a vulnerability.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup and
[docs/architecture.md](docs/architecture.md) for how the code is organized.

## License

[MIT](LICENSE)
