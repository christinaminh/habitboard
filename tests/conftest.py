from pathlib import Path

import pytest

from habitboard import auth
from habitboard.storage.database import Database
from habitboard.storage.store import Store


@pytest.fixture(autouse=True)
def fast_passwords(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hashing is slow on purpose, which tests do not need."""
    monkeypatch.setitem(auth._COST, "n", 16)


@pytest.fixture
def database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "habitboard.db")
    database.migrate()
    return database


@pytest.fixture
def store(database: Database) -> Store:
    return Store(database)
