# Backups

The server makes a backup every day, as soon as the new day starts, or when it starts if it was off
then. It keeps 30 of them. **Settings → Your data** shows when the last one was made and whether it
worked, and can make one right away.

Each backup is a single SQLite file, such as `habitboard-2026-06-10.db`, made with SQLite's own backup
feature. It holds everything, including the admin password hash, so keep it private. The settings
file is not in it. Copy `~/.config/habitboard/config.yaml` yourself if you changed it.

## Settings

In `~/.config/habitboard/config.yaml`:

| Setting | Default | |
|---|---|---|
| `backup_dir` | `backups` in `data_dir` | For example a USB drive |
| `backup_keep` | `30` | How many days to keep |
| `backup_command` | none | Runs after each backup, to copy it elsewhere |

Restart the server after a change: `systemctl --user restart habitboard`.

## Copy them to another device

Backups on the same memory card do not help when the card breaks. `backup_command` runs in a shell
with the new file in `$HABITBOARD_BACKUP_FILE`, for example:

```yaml
backup_command: scp "$HABITBOARD_BACKUP_FILE" me@other-computer.local:backups/
```

If it fails, the settings page says why, and the server tries again every 10 minutes.

## Restore

```sh
systemctl --user stop habitboard
~/.local/bin/habitboard --restore ~/.local/share/habitboard/data/backups/habitboard-2026-06-10.db
systemctl --user start habitboard
```

The data from before is saved next to the database first. A backup from an older version works too.
To move to another computer, install Habitboard there and restore a backup, or use the
[export](export-format.md).
