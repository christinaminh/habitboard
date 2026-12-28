# Installing the server

One computer in the home runs the server, and every screen opens it in a browser. It needs 64-bit
Linux with systemd and Python 3.11 or newer, such as Raspberry Pi OS (Bookworm or later), Debian 12
or Ubuntu 24.04. A Raspberry Pi 4 or 5 can run it next to other services.

## Install

> There is no release yet. Until v0.1.0, follow [From a copy of the repository](#from-a-copy-of-the-repository).

```sh
curl -fsSL https://github.com/christinaminh/habitboard/releases/latest/download/install.sh | sh
```

Then set up your household right away. Start on a wall screen, scan the code it shows with a phone, or
open the address the installer shows: the first person to open a new
install chooses the admin password.

- Run it as your normal user, not with `sudo`. It only asks for your password if Python's `venv`
  module is missing, or if your system does not let you start services with the computer.
- If port 8080 is taken, add a port: `... | sh -s -- --port 8090`.
- To change a setting later, run the installer again with `--set`, such as `--set port=8090`. If the
  server does not start with it, the old settings come back.
- Installing downloads Python packages, each checked against a known hash. After that, Habitboard
  never uses the internet.

### From a copy of the repository

This needs [uv](https://docs.astral.sh/uv/) and Git on the computer with the copy.

```sh
scripts/bundle.sh /tmp/habitboard
HABITBOARD_DOWNLOAD=file:///tmp/habitboard sh install.sh
```

To install it on other computers over SSH, copy `deploy.example.env` to `deploy.local.env`, fill in
your devices and run `./deploy.sh`.

## Where things are

| What | Where |
|---|---|
| Household data | `~/.local/share/habitboard/data` |
| Daily backups | `~/.local/share/habitboard/data/backups` |
| Settings | `~/.config/habitboard/config.yaml` ([all settings](../config.example.yaml)) |
| Program | `~/.local/share/habitboard/versions`, with `current` pointing to the one in use |

## Everyday commands

```sh
systemctl --user status habitboard     # Is it running?
systemctl --user restart habitboard    # After changing the settings
journalctl --user-unit habitboard -e     # What went wrong?
~/.local/bin/habitboard --reset-password
```

It starts with the computer, also when nobody logs in, and again if it crashes.

## Upgrade

```sh
~/.local/share/habitboard/current/install.sh
```

This installs the newest release and keeps your data and settings. Add `--version v1.2.3` for a
certain one. The old version runs until the new one is ready. If the new one does not start, the old
one comes back with the data from just before.

An older version cannot read data that a newer one has changed. To go back later, uninstall, restore
a backup from before the upgrade, and install the older version.

## Uninstall

```sh
~/.local/share/habitboard/current/install.sh --uninstall
```

Your data, backups and settings stay until you delete them yourself.
