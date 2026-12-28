import re

import pytest
from fastapi.testclient import TestClient

from habitboard.api.app import create_app
from habitboard.config import Hosting
from habitboard.service import BoardService
from habitboard.storage.store import Store

from .conftest import PASSWORD, SETUP, Clock

PREFIX = {"X-Forwarded-Prefix": "/habits"}


def make(store: Store, clock: Clock, hosting: Hosting) -> TestClient:
    return TestClient(create_app(BoardService(store, clock), hosting=hosting))


@pytest.fixture
def proxied(store: Store, clock: Clock) -> TestClient:
    """What a trusted proxy gets."""
    return make(store, clock, Hosting(trusted_proxies="testclient"))


def files(page: str) -> list[str]:
    return re.findall(r'(?:src|href)="([^"]+)"', page)


@pytest.mark.parametrize("path", ["/", "/screen/bedroom", "/admin", "/habits/admin", "/habits"])
def test_pages_find_their_files_under_the_prefix(proxied: TestClient, path: str) -> None:
    page = proxied.get(path, headers=PREFIX).text

    assert files(page) and all(file.startswith("/habits/static/") for file in files(page))
    for file in files(page):
        assert proxied.get(file, headers=PREFIX).status_code == 200  # The proxy keeps the path
        assert proxied.get(file.removeprefix("/habits"), headers=PREFIX).status_code == 200


def test_a_base_path_from_the_settings(store: Store, clock: Clock) -> None:
    client = make(store, clock, Hosting(base_path="/family/habits"))

    for path in ("/family/habits/", "/"):
        assert files(client.get(path).text)[0].startswith("/family/habits/static/")
    assert client.get("/family/habits/api/v1/health").status_code == 200
    assert client.get("/family/habitsx").status_code == 404


@pytest.mark.parametrize(
    "prefix", ["//evil.example", "/a/../b", "/..", 'x"><script>', "habits", "/a b", "/a,/b"]
)
def test_a_strange_prefix_is_ignored(proxied: TestClient, prefix: str) -> None:
    page = proxied.get("/", headers={"X-Forwarded-Prefix": prefix}).text

    assert all(file.startswith("/static/") for file in files(page))


def test_only_trusted_proxies_are_believed(client: TestClient) -> None:
    assert files(client.get("/", headers=PREFIX).text)[0].startswith("/static/")


def test_devices_behind_a_proxy_have_their_own_login_limit(
    proxied: TestClient, client: TestClient
) -> None:
    assert proxied.post("/api/v1/setup", json=SETUP).status_code == 201

    def log_in(who: str, password: str, server: TestClient = proxied) -> int:
        return server.post(
            "/api/v1/session", json={"password": password}, headers={"X-Forwarded-For": who}
        ).status_code

    while log_in("192.0.2.1", "wrong") == 401:
        pass
    assert log_in("192.0.2.1", PASSWORD) == 429
    # Without a proxy, a device cannot pretend to be another one.
    while log_in("192.0.2.1", "wrong", client) == 401:
        pass
    assert log_in("192.0.2.3", PASSWORD, client) == 429


def test_the_login_stays_with_the_board(proxied: TestClient) -> None:
    response = proxied.post("/api/v1/setup", json=SETUP, headers=PREFIX)

    assert "path=/habits/;" in response.headers["set-cookie"].lower()
    assert response.json()["address"] == "http://testserver/habits/admin"
    # The browser sends it back only for the board.
    assert proxied.get("/habits/api/v1/session", headers=PREFIX).json()["logged_in"] is True
    assert proxied.get("/api/v1/session").json()["logged_in"] is False
    proxied.headers["Habitboard-CSRF"] = response.json()["csrf_token"]
    assert proxied.delete("/habits/api/v1/admin/session", headers=PREFIX).status_code == 204
    assert proxied.get("/habits/api/v1/session", headers=PREFIX).json()["logged_in"] is False


def test_who_may_frame_the_board(client: TestClient, store: Store, clock: Clock) -> None:
    other = make(store, clock, Hosting(frame_ancestors="https://dashboard.example"))

    assert "frame-ancestors 'self'" in client.get("/").headers["content-security-policy"]
    policy = other.get("/").headers["content-security-policy"]
    assert policy.endswith("frame-ancestors https://dashboard.example")
    assert "x-frame-options" not in other.get("/").headers


def test_the_manifest_leads_to_real_addresses(proxied: TestClient) -> None:
    manifest = proxied.get("/habits/manifest.json", headers=PREFIX).json()

    assert manifest["id"] == "habits"
    assert manifest["contract"] == "1.0"
    assert manifest["embeddable"] is True
    for name in ("icon", "entry", "health", "badge"):
        path = manifest[name].removeprefix("./")
        assert proxied.get(f"/habits/{path}", headers=PREFIX).status_code == 200
    assert proxied.get("/healthz").json() == {"status": "ok"}


def test_the_badge_counts_what_is_left(client: TestClient) -> None:
    assert client.get("/badge").json() == {"count": 0}  # Before setup
    session = client.post("/api/v1/setup", json=SETUP).json()
    client.headers["Habitboard-CSRF"] = session["csrf_token"]
    assert client.get("/badge").json() == {"count": 0}

    habit = {
        "name": "Read",
        "owner_id": None,
        "schedule": {"kind": "daily"},
        "goal": {"kind": "checkbox"},
    }
    assert client.post("/api/v1/admin/habits", json=habit).status_code == 201
    assert client.get("/badge").json() == {"count": 2, "label": "2 habits left today"}

    for person, left in ((1, {"count": 1, "label": "1 habit left today"}), (2, {"count": 0})):
        done = {"id": f"tap{person}" * 4, "habit_id": 1, "person_id": person}
        assert client.post("/api/v1/completions", json=done).is_success
        assert client.get("/badge").json() == left
