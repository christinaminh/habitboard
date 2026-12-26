from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from habitboard.core.habits import Checkbox, Count, Daily, Rule, TimesPerWeek
from habitboard.core.household import Household
from habitboard.demo import load_demo
from habitboard.storage.store import Store
from tests.api.conftest import Clock

START = date(2026, 6, 8)


class Home:
    def __init__(self, store: Store) -> None:
        store.save_household(Household("Demo", ZoneInfo("Europe/London")))
        self.ada = store.add_person("Ada", "#0f766e").id
        self.bo = store.add_person("Bo", "#b4451f").id
        self.stretch = store.add_habit("Stretch", self.ada, Rule(START, Daily(), Checkbox())).id
        self.water = store.add_habit(
            "Water", self.ada, Rule(START, Daily(), Count(3, "glasses"))
        ).id
        self.plants = store.add_habit("Plants", None, Rule(START, TimesPerWeek(2), Checkbox())).id


@pytest.fixture
def home(store: Store) -> Home:
    return Home(store)


def tap(client: TestClient, key: str, habit: int, person: int, **extra: Any) -> dict[str, Any]:
    body = {"id": f"tap-{key:0>8}", "habit_id": habit, "person_id": person, **extra}
    response = client.post("/api/v1/completions", json=body)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def habit(client: TestClient, habit_id: int) -> dict[str, Any]:
    board: dict[str, Any] = client.get("/api/v1/board").json()
    found: dict[str, Any] = next(h for h in board["habits"] if h["id"] == habit_id)
    return found


def person(client: TestClient, person_id: int) -> dict[str, Any]:
    board: dict[str, Any] = client.get("/api/v1/board").json()
    found: dict[str, Any] = next(p for p in board["people"] if p["id"] == person_id)
    return found


def test_board_before_setup(client: TestClient) -> None:
    response = client.get("/api/v1/board")

    assert response.status_code == 409
    assert response.json()["error"] == "setup_required"


def test_tap_and_undo(client: TestClient, home: Home) -> None:
    done = tap(client, "a", home.stretch, home.ada)
    assert habit(client, home.stretch)["status"] == "done"
    assert (person(client, home.ada)["done_today"], person(client, home.ada)["due_today"]) == (1, 2)

    for _ in range(2):
        response = client.delete(f"/api/v1/completions/{done['id']}")
        assert response.status_code == 200
        assert response.json()["cancelled_at"]
    assert habit(client, home.stretch)["status"] == "pending"


def test_count_adds_up(client: TestClient, home: Home) -> None:
    tap(client, "a", home.water, home.ada)
    tap(client, "b", home.water, home.ada)
    assert (habit(client, home.water)["amount"], habit(client, home.water)["status"]) == (
        2,
        "pending",
    )

    tap(client, "c", home.water, home.ada)
    assert habit(client, home.water)["status"] == "done"


def test_shared_habit_records_who_did_it(client: TestClient, home: Home) -> None:
    tap(client, "a", home.plants, home.bo)

    plants = habit(client, home.plants)
    assert plants["owner_id"] is None
    assert [c["person_id"] for c in plants["completions"]] == [home.bo]
    assert plants["schedule"] == {"kind": "times_per_week", "times": 2, "done_this_week": 1}
    assert person(client, home.bo)["due_today"] == 0


def test_board_resets_at_the_reset_time(client: TestClient, home: Home, clock: Clock) -> None:
    tap(client, "a", home.stretch, home.ada)
    ends_at = datetime.fromisoformat(client.get("/api/v1/board").json()["day_ends_at"])
    assert ends_at == datetime(2026, 6, 11, 2, tzinfo=UTC)  # 3am in London

    clock.now = ends_at - timedelta(seconds=1)
    assert habit(client, home.stretch)["status"] == "done"
    clock.now = ends_at
    assert habit(client, home.stretch)["status"] == "pending"
    assert habit(client, home.stretch)["streak"] == {"current": 1, "longest": 1, "unit": "day"}


def test_recent_days_show_misses(client: TestClient, home: Home) -> None:
    tap(client, "a", home.stretch, home.ada, day="2026-06-08")

    recent = {d["day"]: d["status"] for d in habit(client, home.stretch)["recent"]}
    assert len(recent) == 7
    assert recent["2026-06-07"] == "not_due"
    assert recent["2026-06-08"] == "done"
    assert recent["2026-06-09"] == "missed"
    assert recent["2026-06-10"] == "pending"


@pytest.mark.parametrize("day", ["2026-06-02", "2026-06-11"])
def test_only_recent_days_can_be_changed(client: TestClient, home: Home, day: str) -> None:
    body = {"id": "tap-00000001", "habit_id": home.stretch, "person_id": home.ada, "day": day}

    response = client.post("/api/v1/completions", json=body)

    assert response.status_code == 409
    assert response.json()["error"] == "not_allowed"


def test_old_completions_cannot_be_undone(client: TestClient, home: Home, clock: Clock) -> None:
    done = tap(client, "a", home.stretch, home.ada)
    clock.now += timedelta(days=8)

    assert client.delete(f"/api/v1/completions/{done['id']}").status_code == 409


def test_unknown_and_invalid_requests(client: TestClient, home: Home) -> None:
    def post(**changes: Any) -> int:
        body = {"id": "tap-00000001", "habit_id": home.stretch, "person_id": home.ada, **changes}
        return client.post("/api/v1/completions", json=body).status_code

    assert post(habit_id=99) == 404
    assert post(person_id=99) == 404
    assert post(person_id=home.bo) == 409
    assert post(id="short") == 422
    assert post(amount=0) == 422
    assert client.delete("/api/v1/completions/missing").status_code == 404


def test_other_websites_cannot_send_taps(client: TestClient, home: Home) -> None:
    """A page elsewhere can only post simple content types, without asking permission first."""
    body = f'{{"id": "tap-00000001", "habit_id": {home.stretch}, "person_id": {home.ada}}}'

    simple = client.post(
        "/api/v1/completions", content=body, headers={"content-type": "text/plain"}
    )
    preflight = client.options(
        "/api/v1/completions",
        headers={"origin": "http://example.com", "access-control-request-method": "POST"},
    )

    assert simple.status_code == 422
    assert "access-control-allow-origin" not in preflight.headers
    assert habit(client, home.stretch)["amount"] == 0


def test_page_only_loads_its_own_files(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_demo_household(client: TestClient, store: Store, clock: Clock) -> None:
    load_demo(store, clock.now)

    board = client.get("/api/v1/board").json()

    assert [p["name"] for p in board["people"]] == ["Ada", "Bo", "Kit"]
    assert any(d["status"] == "missed" for h in board["habits"] for d in h["recent"])
    assert any(h["owner_id"] is None for h in board["habits"])


def test_board_is_rebuilt_only_after_a_change(client: TestClient, home: Home) -> None:
    def revision() -> int:
        return int(client.get("/api/v1/board").json()["revision"])

    before = revision()
    assert revision() == before

    tap(client, "a", home.stretch, home.ada)
    assert revision() > before


def test_adding_screens(client: TestClient, home: Home) -> None:
    def add(**body: Any) -> Any:
        return client.post("/api/v1/screens", json=body)

    assert add(name=" Living room ").json()["slug"] == "living-room"
    assert add(name="Bedroom", default_person_id=home.bo).status_code == 201
    assert add(name="Bedroom", default_person_id=99).status_code == 404
    assert add(name="  ").status_code == 422

    screens = client.get("/api/v1/board").json()["screens"]
    assert [(s["name"], s["default_person_id"]) for s in screens] == [
        ("Bedroom", home.bo),
        ("Living room", None),
    ]
    assert client.get("/screen/bedroom").status_code == 200
