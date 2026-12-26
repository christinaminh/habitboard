from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from habitboard.api.app import create_app
from habitboard.service import BoardService
from habitboard.storage.store import Store


class Clock:
    """A clock that tests can move. Starts on Wednesday, 10 June 2026, at noon UTC."""

    def __init__(self) -> None:
        self.now = datetime(2026, 6, 10, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(store: Store, clock: Clock) -> TestClient:
    return TestClient(create_app(BoardService(store, clock)))
