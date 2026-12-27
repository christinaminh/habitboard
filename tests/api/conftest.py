from datetime import UTC, datetime
from typing import Any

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


PASSWORD = "a long password"

SETUP: dict[str, Any] = {
    "household": {"name": "Home", "time_zone": "Europe/London", "week_start": 0},
    "password": PASSWORD,
    "people": [{"name": "Ada", "color": "#0F766E"}, {"name": "Bo", "color": "#b4451f"}],
}


@pytest.fixture
def client(store: Store, clock: Clock) -> TestClient:
    return TestClient(create_app(BoardService(store, clock)))


@pytest.fixture
def admin(client: TestClient) -> TestClient:
    """A newly set up household of Ada (1) and Bo (2), logged in."""
    session = client.post("/api/v1/setup", json=SETUP)
    assert session.status_code == 201, session.text
    client.headers["Habitboard-CSRF"] = session.json()["csrf_token"]
    return client
