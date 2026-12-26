import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from habitboard.storage.database import Database

WRITER = """
import sys
from pathlib import Path
from habitboard.storage.database import Database

database = Database(Path(sys.argv[1]))
n = 0
while True:
    n += 1
    with database.write() as db:
        db.execute("INSERT INTO people (name, color, avatar) VALUES (?, '', '{}')", (str(n),))
        db.execute("INSERT INTO people (name, color, avatar) VALUES (?, '', '{}')", (str(n),))
    print(n, flush=True)
"""


def names(database: Database) -> list[str]:
    with database.read() as db:
        return [row["name"] for row in db.execute("SELECT name FROM people ORDER BY id")]


def test_uses_durable_settings(database: Database) -> None:
    with database.read() as db:
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert db.execute("PRAGMA synchronous").fetchone()[0] == 2
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_failed_write_changes_nothing(database: Database) -> None:
    with pytest.raises(RuntimeError), database.write() as db:
        db.execute("INSERT INTO people (name, color, avatar) VALUES ('Ada', '', '{}')")
        raise RuntimeError

    assert names(database) == []


def test_read_view_cannot_write(database: Database) -> None:
    with pytest.raises(sqlite3.OperationalError), database.read() as db:
        db.execute("DELETE FROM people")


def test_killed_writer_loses_nothing_it_confirmed(database: Database) -> None:
    writer = subprocess.Popen(
        [sys.executable, "-c", WRITER, str(database.path)], stdout=subprocess.PIPE, text=True
    )
    assert writer.stdout
    for line in writer.stdout:
        if int(line) >= 20:
            break
    writer.kill()
    confirmed = 20 + len(writer.stdout.readlines())
    writer.stdout.close()
    writer.wait()

    with database.read() as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    saved = names(database)
    assert len(saved) >= 2 * confirmed
    assert len(saved) % 2 == 0, "half of a transaction was saved"


def test_copy_includes_recent_writes(database: Database, tmp_path: Path) -> None:
    with database.write() as db:
        db.execute("INSERT INTO people (name, color, avatar) VALUES ('Ada', '', '{}')")

    database.copy_to(tmp_path / "copy.db")

    assert names(Database(tmp_path / "copy.db")) == ["Ada"]
    assert not (tmp_path / "copy.db.partial").exists()
