import sqlite3
import sys
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from habitboard.backup import Backups, restore
from habitboard.demo import load_demo
from habitboard.storage.database import Database, DatabaseError
from habitboard.storage.store import Store

NOW = datetime(2026, 6, 10, 12, tzinfo=UTC)


class Day:
    today: date | None = date(2026, 6, 10)

    def __call__(self) -> date | None:
        return self.today


@pytest.fixture
def day() -> Day:
    return Day()


@pytest.fixture
def backups(store: Store, database: Database, day: Day, tmp_path: Path) -> Backups:
    load_demo(store, NOW)
    return Backups(database, tmp_path / "backups", day, keep=2)


def names(backups: Backups) -> list[str]:
    return [file.name for file in backups.files()]


def test_one_backup_a_day_and_old_ones_go(backups: Backups, day: Day) -> None:
    for number in (10, 10, 11, 12):
        day.today = date(2026, 6, number)
        backups.run_if_due()

    assert names(backups) == ["habitboard-2026-06-12.db", "habitboard-2026-06-11.db"]
    # Each is a single file that works on its own.
    assert len(list(backups.folder.iterdir())) == 2


def test_other_files_are_left_alone(backups: Backups, day: Day) -> None:
    backups.folder.mkdir()
    mine = backups.folder / "habitboard-2020-01-01 mine.db"
    mine.write_text("keep")
    for number in range(1, 5):
        day.today = date(2026, 6, number)
        backups.run()

    assert mine.exists()


def test_nothing_before_setup(backups: Backups, day: Day) -> None:
    day.today = None

    backups.run_if_due()

    assert backups.run() is None
    assert names(backups) == []


def test_a_failure_is_shown_and_tried_again(backups: Backups) -> None:
    backups.folder.write_text("in the way")
    backups.run_if_due()
    assert backups.problem

    backups.folder.unlink()
    backups.run_if_due()

    assert backups.problem is None
    assert len(names(backups)) == 1


def test_command_gets_the_file(backups: Backups, database: Database, tmp_path: Path) -> None:
    copy = tmp_path / "elsewhere.db"
    script = tmp_path / "copy.py"
    script.write_text(
        "import os, shutil, sys\n"
        "shutil.copy(os.environ['HABITBOARD_BACKUP_FILE'], sys.argv[1])\n"
        "sys.exit('no space' if sys.argv[2:] else 0)\n"
    )
    command = f'"{sys.executable}" "{script}" "{copy}"'
    today = date(2026, 6, 10)

    Backups(database, tmp_path / "a", lambda: today, command=command).run()
    failing = Backups(database, tmp_path / "b", lambda: today, command=f"{command} fail")
    failing.run_if_due()

    assert copy.stat().st_size > 0
    assert failing.problem and "no space" in failing.problem
    assert len(names(failing)) == 1  # The local backup is still there.


def test_restore_brings_everything_back(backups: Backups, store: Store, database: Database) -> None:
    file = backups.run()
    assert file
    before = store.daily_totals(), store.habits()
    for tap in store.completions():
        store.cancel(tap.id, NOW)
    content = file.read_bytes()

    saved = restore(database, file, NOW)

    assert (store.daily_totals(), store.habits()) == before
    assert file.read_bytes() == content
    assert saved and Store(Database(saved)).daily_totals() == {}


def test_restore_on_a_new_install(backups: Backups, tmp_path: Path) -> None:
    file = backups.run()
    assert file
    other = Database(tmp_path / "new" / "habitboard.db")

    assert restore(other, file, NOW) is None

    assert Store(other).household()


def test_restore_refuses_other_files(backups: Backups, store: Store, tmp_path: Path) -> None:
    text = tmp_path / "text.db"
    text.write_text("hello " * 500)
    empty = tmp_path / "empty.db"
    with closing(sqlite3.connect(empty)) as db:
        db.execute("CREATE TABLE notes (id)")
    newer = backups.run()
    assert newer
    with closing(sqlite3.connect(newer)) as db:
        db.execute("PRAGMA user_version = 999")
    before = store.daily_totals()

    for file in (text, empty, newer, tmp_path / "missing.db"):
        with pytest.raises(DatabaseError):
            restore(Database(tmp_path / "habitboard.db"), file, NOW)

    assert store.daily_totals() == before
