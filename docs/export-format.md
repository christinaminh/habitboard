# Export format

**Settings → Download everything** saves the whole household as one JSON file. Importing it replaces
everything on another Habitboard. The API is `GET /api/v1/admin/export` and
`POST /api/v1/admin/import`, and both need a login.

The file holds names, pictures and habits, so keep it private. It never includes the admin password
or who is logged in.

## Version 1

| Field | Content |
|---|---|
| `format` | Always `habitboard` |
| `version` | `1` |
| `app_version`, `exported_at` | Where the file came from. Not used on import |
| `household` | `name`, `time_zone` (IANA), `day_reset`, `locale`, `week_start` (Monday is 0) |
| `people` | In order. `id`, `name`, `color`, `avatar`, `joined_on`, `archived_at` |
| `images` | Avatar pictures by ID, as base64 PNGs of at most 512 × 512 pixels |
| `habits` | In order. `id`, `name`, `icon`, `owner_id` (null if shared), `time_of_day`, `cue`, `small_step`, `topic` (null if found from the name), `parent_id` (null if it is not a subtask), `archived_on`, `rules` |
| `reasons` | Why a habit matters to someone: `habit_id`, `person_id`, `why` |
| `completions` | One for each tap: `id`, `habit_id`, `person_id`, `day`, `completed_at`, `amount`, `cancelled_at` |
| `screens` | `slug`, `name`, `default_person_id` (null shows everyone), `idle_seconds`, `night_mode` (`on`, `dim` or `off`), `night_starts_at`, `night_ends_at` |

- Moments such as `completed_at` are ISO 8601 with a time zone. Days such as `day` are dates in the
  household's time zone, and begin at `day_reset`.
- A habit's `rules` say how often and how much from `effective_from` on:
  - `schedule.kind` is `daily`, `weekdays` (with `days`), `times_per_week` (with `times` and
    `week_start`) or `paused`.
  - `goal.kind` is `checkbox` or `count` (with `target` and `unit`).
- Undone taps have `cancelled_at` and do not count.

The exact shapes are in `/openapi.json` as `Export`.

## Importing

- The file is checked completely first. If anything is wrong, nothing changes.
- The database is copied next to the live one as `habitboard.db.before-import-<UTC time>`.
- Unknown fields are refused rather than dropped.

## Changes to the format

Any change to the fields gets a new `version`. Newer releases will keep reading older versions.
