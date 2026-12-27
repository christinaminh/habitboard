from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import PASSWORD, Clock
from tests.api.test_admin import add_habit


def history(client: TestClient, start: str, end: str) -> list[dict[str, Any]]:
    response = client.get("/api/v1/history", params={"person_id": 1, "start": start, "end": end})
    assert response.status_code == 200, response.text
    result: list[dict[str, Any]] = response.json()
    return result


def set_amount(client: TestClient, habit: int, day: str, amount: int) -> int:
    path = f"/api/v1/history/{habit}/1/{day}"
    return client.put(path, json={"amount": amount}).status_code


@pytest.fixture
def water(admin: TestClient, clock: Clock) -> int:
    """A daily count of 8 that began on 10 June. It is now 24 June."""
    goal = {"kind": "count", "target": 8, "unit": "glasses"}
    habit: int = add_habit(admin, name="Water", goal=goal)["id"]
    clock.now += timedelta(days=14)
    admin.cookies.clear()
    return habit


def test_correcting_a_count(admin: TestClient, water: int) -> None:
    amounts = []
    for amount in (3, 8, 5, 0):
        assert set_amount(admin, water, "2026-06-22", amount) == 204
        [habit] = history(admin, "2026-06-22", "2026-06-22")
        amounts.append((habit["days"][0]["amount"], habit["days"][0]["status"]))

    assert amounts == [(3, "missed"), (8, "done"), (5, "missed"), (0, "missed")]


def test_checkboxes_are_only_done_once(admin: TestClient) -> None:
    habit = add_habit(admin)["id"]
    for _ in range(2):
        assert set_amount(admin, habit, "2026-06-10", 1) == 204

    [item] = history(admin, "2026-06-10", "2026-06-10")
    assert item["days"][0]["amount"] == 1


def test_older_days_need_a_login(admin: TestClient, water: int) -> None:
    [habit] = history(admin, "2026-06-08", "2026-06-25")
    editable = [day["day"][-2:] for day in habit["days"] if day["can_edit"]]
    assert editable == [str(n) for n in range(17, 25)]
    assert set_amount(admin, water, "2026-06-16", 8) == 409

    login = admin.post("/api/v1/session", json={"password": PASSWORD}).json()
    admin.headers["Habitboard-CSRF"] = login["csrf_token"]
    [habit] = history(admin, "2026-06-08", "2026-06-25")
    assert next(day["day"][-2:] for day in habit["days"] if day["can_edit"]) == "10"
    assert set_amount(admin, water, "2026-06-16", 8) == 204
    assert set_amount(admin, water, "2026-06-25", 8) == 409  # Not yet
    assert set_amount(admin, water, "2026-06-09", 8) == 409  # Before it began


def test_ranges_are_limited(admin: TestClient) -> None:
    for start, end in (("2026-06-02", "2026-06-01"), ("2026-01-01", "2026-06-01")):
        params = {"person_id": "1", "start": start, "end": end}
        assert admin.get("/api/v1/history", params=params).status_code == 409


def test_archived_habits_stay_in_the_history(admin: TestClient, clock: Clock) -> None:
    habit = add_habit(admin)["id"]
    admin.post(f"/api/v1/admin/habits/{habit}/archive")
    clock.now += timedelta(days=3)

    assert [item["archived"] for item in history(admin, "2026-06-08", "2026-06-14")] == [True]
    assert history(admin, "2026-06-11", "2026-06-14") == []
