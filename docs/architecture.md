# Architecture

One server process per household serves the API, the web UI and live updates, and stores data in
SQLite. Displays are browsers.

| Path | Responsibility |
|---|---|
| `src/habitboard/core/` | Pure logic: people, habits, schedules, day boundaries, streaks |
| `src/habitboard/storage/` | SQLite, migrations, backups, export and import |
| `src/habitboard/api/` | REST API and live updates |
| `src/habitboard/web/` | Board and admin UI, translations |
| `helpers/pi/` | Optional Raspberry Pi kiosk and backlight helpers |

## Rules

- `core` imports only the standard library and itself. A test enforces this.
- The server never depends on `helpers/`; those run separately on a display.

## Planned design

These decisions guide work that is not built yet.

- **Completions are events.** Each stores a UTC time, the person, and the habit day it counted for.
  Streaks are calculated from them. Undo marks an event as cancelled instead of deleting it.
- **Settings never rewrite history.** Habit schedules are stored with the date they took effect.
- **Retries are safe.** Clients give each tap a unique ID, so a repeated request counts once.
- **Sync uses Server-Sent Events.** After reconnecting, a client reloads the full current state.
