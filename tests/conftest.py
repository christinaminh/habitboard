from pathlib import Path

import pytest

from habitboard.storage.database import Database
from habitboard.storage.store import Store


@pytest.fixture
def database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "habitboard.db")
    database.migrate()
    return database


@pytest.fixture
def store(database: Database) -> Store:
    return Store(database)
