# Changelog

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
[Semantic Versioning](https://semver.org).

## Unreleased

### Added

- Project scaffolding, a server with a health endpoint, and CI.
- Rules for habit days, schedules, goals and streaks, and a SQLite database with migrations.
- A REST API and a touch board with undo, and light and dark themes. The main screen shows everyone's
  tasks, and each person has their own page with streaks.
- Shared habits, which each person does and tracks themselves.
- Live updates on every screen, with a notice when a screen loses its connection.
- Named screens with their own default view.
- First-run setup in the browser, and a password-protected settings page to add, edit, reorder and
  archive habits.
- One list of habits that anyone can drag into another order, with a tiny mark for the time of day.
- [Embedded mode](docs/embedding.md): the board can run under a path behind a proxy, inside a home screen
  that decides about night and themes. It follows version 1.0 of the [display contract](docs/display-contract.md).
- `manage_displays: false`, for homes where something else looks after the displays, and a script that
  removes the kiosk.
- `install.sh --set`, to change settings with a way back.
- The keyboard on wall screens has emojis, also for a habit's icon.
- Leaving the editor with unsaved changes asks first, and its Save button is always in view.
- A button below the list adds a habit. Archiving a habit and correcting a past day can be undone.
- Sliding a habit to the left shows a button to edit it, without a password. Adding or archiving habits needs it.
- Subtasks can be folded away, on each screen separately.
- Subtasks, which can be done one by one or all at once with the habit they belong to.
- Past days as a grid of habits and days, by week or month. A person's page opens on it.
- Flames beside streaks that grow at 3, 7, 30 and 100 days, and around a check mark that was just tapped.
- Setup on a wall screen with its own keyboard, or on a phone with a QR code.
- Night mode for each screen: dimmed or off, with wake on touch. On a Raspberry Pi the backlight follows.
- A notice when a screen loses its connection, and kiosks that wait for the server.
- An installer that runs the server as a systemd service without root, and goes back to the old version
  if an upgrade does not start.
- Daily backups, with an optional command to copy them elsewhere, and a way to restore one.
- `deploy.sh`, to install the last commit on your own devices.
- Changes that another website asks for are refused.
- Settings from a file or environment variables, and a `--demo` mode.
- A kiosk setup script for Raspberry Pi OS, with a placeholder page that tests touch.
