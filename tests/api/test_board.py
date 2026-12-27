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
        self.read = store.add_habit("Read", None, Rule(START, Daily(), Checkbox())).id
        self.run = store.add_habit("Run", None, Rule(START, TimesPerWeek(2), Checkbox())).id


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


def progress(client: TestClient, habit_id: int, person_id: int) -> dict[str, Any]:
    people = habit(client, habit_id)["people"]
    found: dict[str, Any] = next(p for p in people if p["person_id"] == person_id)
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
    assert progress(client, home.stretch, home.ada)["status"] == "done"
    assert (person(client, home.ada)["done_today"], person(client, home.ada)["due_today"]) == (1, 3)

    for _ in range(2):
        response = client.delete(f"/api/v1/completions/{done['id']}")
        assert response.status_code == 200
        assert response.json()["cancelled_at"]
    assert progress(client, home.stretch, home.ada)["status"] == "pending"


def test_count_adds_up(client: TestClient, home: Home) -> None:
    tap(client, "a", home.water, home.ada)
    tap(client, "b", home.water, home.ada)
    assert (
        progress(client, home.water, home.ada)["amount"],
        progress(client, home.water, home.ada)["status"],
    ) == (
        2,
        "pending",
    )

    tap(client, "c", home.water, home.ada)
    assert progress(client, home.water, home.ada)["status"] == "done"


def test_everyone_does_a_shared_habit_themselves(client: TestClient, home: Home) -> None:
    tap(client, "a", home.read, home.bo)

    assert habit(client, home.read)["owner_id"] is None
    assert progress(client, home.read, home.bo)["status"] == "done"
    assert progress(client, home.read, home.ada)["status"] == "pending"
    assert (person(client, home.bo)["done_today"], person(client, home.bo)["due_today"]) == (1, 1)
    assert person(client, home.ada)["done_today"] == 0

    tap(client, "b", home.read, home.ada)
    client.delete("/api/v1/completions/tap-0000000a")
    assert progress(client, home.read, home.bo)["status"] == "pending"
    assert progress(client, home.read, home.ada)["status"] == "done"


def test_shared_weekly_habit_counts_each_person(client: TestClient, home: Home) -> None:
    tap(client, "a", home.run, home.bo, day="2026-06-08")
    tap(client, "b", home.run, home.bo, day="2026-06-09")
    tap(client, "c", home.run, home.ada)

    assert habit(client, home.run)["schedule"] == {"kind": "times_per_week", "times": 2}
    bo, ada = (progress(client, home.run, p) for p in (home.bo, home.ada))
    assert (bo["done_this_week"], bo["status"], bo["streak"]["current"]) == (2, "not_due", 1)
    assert (ada["done_this_week"], ada["status"], ada["streak"]["current"]) == (1, "done", 0)


def test_personal_habit_lists_only_its_owner(client: TestClient, home: Home) -> None:
    assert [p["person_id"] for p in habit(client, home.stretch)["people"]] == [home.ada]


def test_new_person_has_not_missed_shared_habits(
    client: TestClient, home: Home, store: Store
) -> None:
    kit = store.add_person("Kit", "#6d3fb0", joined_on=date(2026, 6, 10)).id

    recent = progress(client, home.read, kit)["recent"]
    assert [d["status"] for d in recent] == ["not_due"] * 6 + ["pending"]
    early = {"id": "tap-00000001", "habit_id": home.read, "person_id": kit, "day": "2026-06-09"}
    assert client.post("/api/v1/completions", json=early).status_code == 409


def test_board_resets_at_the_reset_time(client: TestClient, home: Home, clock: Clock) -> None:
    tap(client, "a", home.stretch, home.ada)
    ends_at = datetime.fromisoformat(client.get("/api/v1/board").json()["day_ends_at"])
    assert ends_at == datetime(2026, 6, 11, 2, tzinfo=UTC)  # 3am in London

    clock.now = ends_at - timedelta(seconds=1)
    assert progress(client, home.stretch, home.ada)["status"] == "done"
    clock.now = ends_at
    assert progress(client, home.stretch, home.ada)["status"] == "pending"
    assert progress(client, home.stretch, home.ada)["streak"] == {
        "current": 1,
        "longest": 1,
        "unit": "day",
    }


def test_recent_days_show_misses(client: TestClient, home: Home) -> None:
    tap(client, "a", home.stretch, home.ada, day="2026-06-08")

    recent = {d["day"]: d["status"] for d in progress(client, home.stretch, home.ada)["recent"]}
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
    assert progress(client, home.stretch, home.ada)["amount"] == 0


def test_page_only_loads_its_own_files(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_demo_household(client: TestClient, store: Store, clock: Clock) -> None:
    load_demo(store, clock.now)

    board = client.get("/api/v1/board").json()

    assert [p["name"] for p in board["people"]] == ["Ada", "Bo", "Kit"]
    assert any(
        d["status"] == "missed" for h in board["habits"] for p in h["people"] for d in p["recent"]
    )
    assert {len(h["people"]) for h in board["habits"]} == {1, 3}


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
