# Architecture

One server process per household serves the API, the web UI and live updates, and stores data in
SQLite. Displays are browsers.

| Path | Responsibility |
|---|---|
| `src/habitboard/core/` | Pure logic: people, habits, schedules, day boundaries, streaks |
| `src/habitboard/storage/` | SQLite, migrations, export and import |
| `src/habitboard/service.py` | What the board shows and does, combining `core` and `storage` |
| `src/habitboard/api/` | REST API and live updates. The schema is at `/openapi.json` |
| `src/habitboard/web/` | Board and admin UI, translations |
| `src/habitboard/backup.py` | Daily backups and restoring |
| `install.sh`, `scripts/bundle.sh` | Installing as a systemd user service, from a bundle made from a commit |
| `deploy/caddy/`, `examples/shell/` | Serving the board under a path, and a minimal home screen around it |
| `helpers/pi/` | Optional Raspberry Pi kiosk and backlight helpers |

## Rules

- `core` imports only the standard library and itself. A test enforces this.
- The server never depends on `helpers/`; those run separately on a display.

## Data

- **Completions are events.** Each stores a UTC time, the person, and the habit day it counted for.
  Streaks are calculated from them. Undo marks an event as cancelled instead of deleting it.
- **Settings never rewrite history.** Habit schedules are stored with the date they took effect.
- **Retries are safe.** Clients give each tap a unique ID, so a repeated request counts once.
- **Migrations** are numbered SQL files in `storage/migrations/`, each run in one transaction. An
  existing database is copied next to itself first. Never edit a released migration. Add a new one
  with a dump in `tests/migrations/schemas/`.
- **Writes survive power cuts.** SQLite runs in WAL mode with full synchronization.

See [how days, weeks and streaks work](habit-rules.md) for the rules in `core`.

## Live updates

- Every screen keeps one Server-Sent Events connection to `/api/v1/events`. The server sends the
  whole board on connecting, after every change, and when the day resets, so a screen that
  reconnects is up to date at once.
- The board has a revision that goes up with every change. Changing something returns the revision
  that includes it, so a screen never briefly shows an older board after a tap.
- The server sends a ping every 10 seconds. After 25 seconds of silence, a screen shows that it is
  not connected and tries again.
- The board is cached until something changes. Changes must go through `BoardService`, in one server
  process, or screens will not hear about them.

## Screens

`/screen/bedroom` opens the board as a named screen, with its own default view and idle time. A new
device that opens `/` is asked which screen it is, and remembers the answer.

## Addresses

The board can be [served under a path](embedding.md). `api/proxy.py` finds out which one, and pages load
their files from there. In the browser, `place.js` works it out from its own address, and every other
module gets addresses from it. `shell.js` is the only one that talks to a page around the board.
