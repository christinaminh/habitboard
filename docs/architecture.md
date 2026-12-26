# Architecture

One server process per household serves the API, the web UI and live updates, and stores data in
SQLite. Displays are browsers.

| Path | Responsibility |
|---|---|
| `src/habitboard/core/` | Pure logic: people, habits, schedules, day boundaries, streaks |
| `src/habitboard/storage/` | SQLite, migrations, backups, export and import |
| `src/habitboard/service.py` | What the board shows and does, combining `core` and `storage` |
| `src/habitboard/api/` | REST API and live updates. The schema is at `/openapi.json` |
| `src/habitboard/web/` | Board and admin UI, translations |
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

## Planned design

- **Sync uses Server-Sent Events.** After reconnecting, a client reloads the full current state.
