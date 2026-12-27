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
- Settings from a file or environment variables, and a `--demo` mode.
- A kiosk setup script for Raspberry Pi OS, with a placeholder page that tests touch.
