"""Every released schema must upgrade cleanly.

`schemas/` holds a dump with sample data for each version. When adding a migration, add its dump
too, and never edit an old migration or dump.
"""

import sqlite3
from contextlib import closing
from datetime import date, time
from pathlib import Path

import pytest

from habitboard.core.habits import totals_by_day
from habitboard.core.screens import Night, NightMode, Screen
from habitboard.core.streaks import habit_streak
from habitboard.storage.database import Database, DatabaseError, Migration, load_migrations
from habitboard.storage.store import Store

SCHEMAS = sorted((Path(__file__).parent / "schemas").glob("v*.sql"))
LATEST = len(load_migrations())


def schema(database: Database) -> dict[str, str]:
    with database.read() as db:
        rows = db.execute(
            "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'"
        )
        return {row["name"]: " ".join(row["sql"].split()) for row in rows}


def load(path: Path, dump: Path) -> Database:
    with closing(sqlite3.connect(path)) as db:
        db.executescript(dump.read_text("utf-8"))
    return Database(path)


def test_every_version_has_a_dump() -> None:
    assert [dump.stem for dump in SCHEMAS] == [f"v{n:04}" for n in range(1, LATEST + 1)]


@pytest.mark.parametrize("dump", SCHEMAS, ids=lambda dump: dump.stem)
def test_upgrade_keeps_data_and_matches_a_new_install(
    dump: Path, tmp_path: Path, database: Database
) -> None:
    old = load(tmp_path / "old.db", dump)
    assert old.version() == int(dump.stem[1:])

    old.migrate()

    assert old.version() == LATEST
    assert schema(old) == schema(database)
    with old.read() as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    store = Store(old)
    household = store.household()
    assert household and household.name == "Demo household"
    assert [p.name for p in store.people()] == ["Ada", "Bo"]
    stretch = store.habits()[0]
    totals = totals_by_day(store.completions(habit_id=stretch.id))
    assert habit_streak(stretch, totals, date(2026, 6, 3)).current == 3
    joined = date(2026, 6, 2) if dump.stem >= "v0003" else None
    assert [p.joined_on for p in store.people()] == [None, joined]
    assert store.password_hash() == ("hash" if dump.stem >= "v0004" else None)
    assert store.reasons() == ({(1, 1): "To feel well"} if dump.stem >= "v0006" else {})
    parents = [habit.parent_id for habit in store.habits()]
    assert parents == ([None, None, 3] if dump.stem >= "v0009" else [None, None, None])
    if dump.stem >= "v0002":
        night = Night(NightMode.OFF, time(21, 30), time(6)) if dump.stem >= "v0008" else Night()
        assert store.screens() == [Screen(1, "kitchen", "Kitchen", 1, 90, night)]


def test_migrating_twice_changes_nothing(database: Database) -> None:
    before = schema(database)

    database.migrate()

    assert schema(database) == before
    assert list(database.path.parent.glob("*.before-*")) == []


def test_upgrade_makes_a_copy_first(tmp_path: Path) -> None:
    database = load(tmp_path / "old.db", SCHEMAS[0])
    first = load_migrations()[:1]

    database.migrate([*first, Migration(2, "drop", "DELETE FROM completions;")])

    assert Store(database).completions() == []
    copy = Database(tmp_path / "old.db.before-v2")
    assert copy.version() == 1
    assert Store(copy).completions()


def test_failed_migration_rolls_back(tmp_path: Path) -> None:
    database = load(tmp_path / "old.db", SCHEMAS[0])
    before = schema(database)
    broken = Migration(2, "broken", "CREATE TABLE extra (id INTEGER);\nDELETE FROM nowhere;")

    with pytest.raises(DatabaseError, match="broken"):
        database.migrate([*load_migrations()[:1], broken])

    assert database.version() == 1
    assert schema(database) == before


def test_refuses_a_newer_database(database: Database) -> None:
    with database.write() as db:
        db.execute(f"PRAGMA user_version = {LATEST + 1}")

    with pytest.raises(DatabaseError, match="newer version"):
        database.migrate()
