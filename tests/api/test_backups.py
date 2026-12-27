from pathlib import Path

from fastapi.testclient import TestClient

from habitboard.api.app import create_app
from habitboard.backup import Backups
from habitboard.service import BoardService
from habitboard.storage.database import Database
from habitboard.storage.store import Store
from tests.api.conftest import SETUP, Clock


def test_backing_up_from_the_settings(
    store: Store, database: Database, clock: Clock, tmp_path: Path
) -> None:
    board = BoardService(store, clock)
    backups = Backups(database, tmp_path / "backups", lambda: board.today())
    client = TestClient(create_app(board, backups=backups))
    assert client.get("/api/v1/admin/backups").status_code == 401
    token = client.post("/api/v1/setup", json=SETUP).json()["csrf_token"]
    assert client.get("/api/v1/admin/backups").json()["last_at"] is None
    assert client.post("/api/v1/admin/backups").status_code == 401  # Without the CSRF token

    done = client.post("/api/v1/admin/backups", headers={"Habitboard-CSRF": token}).json()

    assert (done["count"], done["problem"], done["keep"]) == (1, None, 30)
    assert done["last_at"]


def test_a_failed_backup_says_why(admin: TestClient) -> None:
    assert admin.get("/api/v1/admin/backups").json() is None
    assert admin.post("/api/v1/admin/backups").status_code == 404
