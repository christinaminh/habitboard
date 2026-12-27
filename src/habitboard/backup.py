"""Daily backups of the database, and restoring one."""

import logging
import os
import re
import sqlite3
import subprocess
import threading
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from habitboard.storage.database import Database, DatabaseError, load_migrations

CHECK_SECONDS = 600
COMMAND_TIMEOUT_SECONDS = 3600
NAME = re.compile(r"habitboard-\d{4}-\d{2}-\d{2}\.db")

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class BackupFile:
    name: str
    made_at: datetime
    size: int


class Backups:
    """Keeps one file for each day, in a folder of its own.

    A day's backup is made as soon as the day starts, or when the server starts if it was off then.
    """

    def __init__(
        self,
        database: Database,
        folder: Path,
        today: Callable[[], date | None],
        keep: int = 30,
        command: str = "",
    ) -> None:
        self.folder = folder
        self.keep = keep
        self.copies_elsewhere = bool(command)
        self.problem: str | None = None
        """Why the last backup failed, or None if it worked."""
        self._database = database
        self._today = today
        self._command = command
        self._lock = threading.Lock()
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="backups", daemon=True)

    def files(self) -> list[BackupFile]:
        """Return the backups, newest first."""
        if not self.folder.is_dir():
            return []
        found = []
        for file in self.folder.iterdir():
            if NAME.fullmatch(file.name):
                info = file.stat()
                made_at = datetime.fromtimestamp(info.st_mtime, UTC)
                found.append(BackupFile(file.name, made_at, info.st_size))
        return sorted(found, key=lambda item: item.name, reverse=True)

    def run(self) -> Path | None:
        """Back up now, replacing an earlier backup from today. Does nothing before setup."""
        with self._lock:
            try:
                day = self._today()
                if day is None:
                    return None
                target = self.folder / f"habitboard-{day}.db"
                self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                self._database.copy_to(target)
                for old in self.files()[self.keep :]:
                    (self.folder / old.name).unlink()
                if self._command:
                    _run_command(self._command, target)
            except (OSError, sqlite3.Error, DatabaseError, subprocess.SubprocessError) as error:
                self.problem = str(error)
                log.error("backup failed: %s", error)
                raise
            self.problem = None
            return target

    def run_if_due(self) -> None:
        """Back up unless today already has one that worked. Problems are kept in `problem`."""
        try:
            day = self._today()
            done = day is None or (self.folder / f"habitboard-{day}.db").exists()
            if not done or self.problem:
                self.run()
        except (OSError, sqlite3.Error, DatabaseError, subprocess.SubprocessError) as error:
            self.problem = str(error)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()

    def _watch(self) -> None:
        while not self._stopping.is_set():
            self.run_if_due()
            self._stopping.wait(CHECK_SECONDS)


def _run_command(command: str, file: Path) -> None:
    """Run the household's own command, which finds the file in HABITBOARD_BACKUP_FILE."""
    result = subprocess.run(
        command,
        shell=True,  # It comes from the config file, which only the owner can change.
        env={**os.environ, "HABITBOARD_BACKUP_FILE": str(file)},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=COMMAND_TIMEOUT_SECONDS,
    )
    if result.returncode:
        detail = result.stderr.strip()[-300:] or f"exit code {result.returncode}"
        raise subprocess.SubprocessError(f"backup_command failed: {detail}")


def restore(database: Database, file: Path, now: datetime) -> Path | None:
    """Replace the database with a backup. Returns a copy of what was there before.

    The server must be stopped, because it would keep showing the old board.
    """
    if not file.is_file():
        raise DatabaseError(f"{file} does not exist")
    try:
        # Read-only, so a backup is never changed.
        with closing(sqlite3.connect(f"{file.resolve().as_uri()}?mode=ro", uri=True)) as backup:
            version = backup.execute("PRAGMA user_version").fetchone()[0]
            if backup.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise DatabaseError(f"{file} is damaged")
            if not version or not backup.execute("SELECT count(*) FROM household").fetchone()[0]:
                raise DatabaseError(f"{file} is not a Habitboard backup")
            if version > len(load_migrations()):
                raise DatabaseError(f"{file} was made by a newer version of Habitboard")
            saved = None
            if database.path.exists():
                saved = database.path.with_name(
                    f"{database.path.name}.before-restore-{now:%Y%m%dT%H%M%SZ}"
                )
                database.copy_to(saved)
            database.path.parent.mkdir(parents=True, exist_ok=True)
            # SQLite writes it as one transaction, so a power cut leaves the old data.
            with closing(sqlite3.connect(database.path)) as live:
                backup.backup(live)
    except sqlite3.Error as error:
        raise DatabaseError(f"cannot restore {file}: {error}") from error
    database.migrate()
    return saved
