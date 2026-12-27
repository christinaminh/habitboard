from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import PASSWORD, SETUP, Clock

STRETCH = {"name": "Stretch", "schedule": {"kind": "daily"}, "goal": {"kind": "checkbox"}}


def add_habit(client: TestClient, **changes: Any) -> dict[str, Any]:
    response = client.post("/api/v1/admin/habits", json={**STRETCH, "owner_id": None, **changes})
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def board(client: TestClient) -> dict[str, Any]:
    result: dict[str, Any] = client.get("/api/v1/board").json()
    return result


def test_setup_creates_the_household_once(client: TestClient) -> None:
    assert client.get("/api/v1/session").json()["needs_setup"]

    assert client.post("/api/v1/setup", json=SETUP).status_code == 201

    assert [p["name"] for p in board(client)["people"]] == ["Ada", "Bo"]
    assert board(client)["household"]["time_zone"] == "Europe/London"
    session = client.get("/api/v1/session").json()
    assert (session["needs_setup"], session["logged_in"]) == (False, True)
    assert client.post("/api/v1/setup", json=SETUP).status_code == 409


def test_setup_can_use_the_demo_household(client: TestClient) -> None:
    assert client.post("/api/v1/setup", json={**SETUP, "people": []}).status_code == 201

    assert len(board(client)["people"]) == 3
    assert board(client)["household"]["name"] == "Home"


@pytest.mark.parametrize(
    "changes",
    [
        {"password": "short"},
        {"household": {"name": "Home", "time_zone": "Mars/Olympus"}},
        {"household": {"name": " ", "time_zone": "UTC"}},
        {"people": [{"name": "Ada", "color": "red"}]},
    ],
)
def test_setup_rejects_bad_values(client: TestClient, changes: dict[str, Any]) -> None:
    assert client.post("/api/v1/setup", json={**SETUP, **changes}).status_code == 422
    assert client.get("/api/v1/session").json()["needs_setup"]


def test_login_and_logout(admin: TestClient) -> None:
    assert admin.delete("/api/v1/admin/session").status_code == 204
    assert admin.get("/api/v1/admin/habits").json()["error"] == "login_required"

    wrong = admin.post("/api/v1/session", json={"password": "not this one"})
    assert (wrong.status_code, wrong.json()["error"]) == (401, "wrong_password")
    right = admin.post("/api/v1/session", json={"password": PASSWORD})
    assert right.status_code == 200
    cookie = right.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert admin.get("/api/v1/admin/habits").status_code == 200


def test_changes_need_the_csrf_token(admin: TestClient) -> None:
    body = {**STRETCH, "owner_id": None}
    for token in ("", "wrong"):
        response = admin.post("/api/v1/admin/habits", json=body, headers={"Habitboard-CSRF": token})
        assert response.status_code == 401
    assert board(admin)["habits"] == []


def test_every_admin_route_needs_a_login(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    checked = 0
    for path, methods in paths.items():
        if path.startswith("/api/v1/admin/"):
            for method in methods:
                url = path.replace("{", "").replace("}", "")
                assert client.request(method, url).status_code == 401, (method, path)
                checked += 1
    assert checked > 5


def test_sessions_expire(admin: TestClient, clock: Clock) -> None:
    clock.now += timedelta(days=8)

    assert admin.get("/api/v1/admin/habits").status_code == 401


def test_changing_the_password_logs_out_other_devices(admin: TestClient) -> None:
    old = dict(admin.cookies)
    wrong = {"current": "not this one", "new": "another password"}
    assert admin.put("/api/v1/admin/password", json=wrong).status_code == 401

    changed = admin.put(
        "/api/v1/admin/password", json={"current": PASSWORD, "new": "another password"}
    )
    assert changed.status_code == 200
    assert admin.get("/api/v1/admin/habits").status_code == 200

    admin.cookies.clear()
    admin.cookies.update(old)
    assert admin.get("/api/v1/admin/habits").status_code == 401
    assert admin.post("/api/v1/session", json={"password": PASSWORD}).status_code == 401


def test_new_habits_appear_on_the_board(admin: TestClient) -> None:
    add_habit(admin)
    water = {"kind": "count", "target": 8, "unit": "glasses"}
    add_habit(admin, name="Water", icon="💧", owner_id=1, goal=water)

    stretch, drink = board(admin)["habits"]
    assert [p["person_id"] for p in stretch["people"]] == [1, 2]
    assert [p["person_id"] for p in drink["people"]] == [1]
    assert (drink["icon"], drink["goal"]) == ("💧", water)


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"schedule": {"kind": "weekdays", "days": []}},
        {"schedule": {"kind": "weekdays", "days": [7]}},
        {"schedule": {"kind": "times_per_week", "times": 8}},
        {"schedule": {"kind": "paused"}},
        {"goal": {"kind": "count", "target": 0, "unit": ""}},
    ],
)
def test_bad_habits_are_rejected(admin: TestClient, changes: dict[str, Any]) -> None:
    body = {**STRETCH, "owner_id": None, **changes}
    assert admin.post("/api/v1/admin/habits", json=body).status_code == 422


def test_editing_a_habit_leaves_earlier_days_alone(admin: TestClient, clock: Clock) -> None:
    habit = add_habit(admin, owner_id=1)
    tap = {"id": "tap-00000001", "habit_id": habit["id"], "person_id": 1}
    admin.post("/api/v1/completions", json=tap)
    clock.now += timedelta(days=1)

    goal = {"kind": "count", "target": 3, "unit": "times"}
    body = {**STRETCH, "name": "Stretch more", "goal": goal}
    assert admin.put(f"/api/v1/admin/habits/{habit['id']}", json=body).status_code == 200

    [shown] = board(admin)["habits"]
    assert (shown["name"], shown["goal"]) == ("Stretch more", goal)
    assert [d["status"] for d in shown["people"][0]["recent"]][-2:] == ["done", "pending"]


def test_archived_habit_comes_back_without_missed_days(admin: TestClient, clock: Clock) -> None:
    habit = add_habit(admin, owner_id=1)
    tap = {"id": "tap-00000001", "habit_id": habit["id"], "person_id": 1}
    admin.post("/api/v1/completions", json=tap)
    url = f"/api/v1/admin/habits/{habit['id']}"

    assert admin.post(f"{url}/archive").json()["archived_on"] == "2026-06-10"
    assert board(admin)["habits"] == []
    clock.now += timedelta(days=4)
    assert admin.post(f"{url}/restore").json()["archived_on"] is None

    [progress] = board(admin)["habits"][0]["people"]
    statuses = [d["status"] for d in progress["recent"]]
    assert statuses == ["not_due", "not_due", "done", "not_due", "not_due", "not_due", "pending"]
    assert progress["streak"]["current"] == 1


def test_reordering_habits(admin: TestClient) -> None:
    ids = [add_habit(admin, name=name)["id"] for name in ("One", "Two", "Three")]

    order = {"ids": [ids[2], ids[0], ids[1]]}
    assert admin.put("/api/v1/admin/habits/order", json=order).status_code == 204

    assert [h["name"] for h in board(admin)["habits"]] == ["Three", "One", "Two"]


def test_admin_can_fill_in_older_days(admin: TestClient, clock: Clock) -> None:
    habit = add_habit(admin, owner_id=1)
    clock.now += timedelta(days=20)
    # The session has expired, so log in again.
    session = admin.post("/api/v1/session", json={"password": PASSWORD}).json()
    tap = {"id": "tap-00000001", "habit_id": habit["id"], "person_id": 1, "day": "2026-06-11"}

    assert admin.post("/api/v1/completions", json=tap).status_code == 409
    admin.headers["Habitboard-CSRF"] = session["csrf_token"]
    assert admin.post("/api/v1/completions", json=tap).status_code == 200


def test_board_follows_the_order_of_the_day(admin: TestClient) -> None:
    for name, part in (("Read", "evening"), ("Walk", "any"), ("Stretch", "morning")):
        add_habit(admin, name=name, time_of_day=part, cue=f"Before {name}")

    habits = board(admin)["habits"]
    assert [h["name"] for h in habits] == ["Stretch", "Read", "Walk"]
    assert habits[0]["cue"] == "Before Stretch"


def test_suggestions_follow_when_a_habit_is_done(admin: TestClient, clock: Clock) -> None:
    vitamins = add_habit(admin, name="Vitamins", owner_id=1, time_of_day="morning")["id"]
    add_habit(admin, name="Read", time_of_day="night")
    clock.now = clock.now.replace(hour=21)  # 10pm in London
    for n in range(6):
        body = {"id": f"tap-0000000{n}", "habit_id": vitamins, "person_id": 1}
        assert admin.post("/api/v1/completions", json=body).status_code == 200
        clock.now += timedelta(days=1)

    [found] = board(admin)["suggestions"]
    assert (found["habit_id"], found["time_of_day"], found["days"]) == (vitamins, "night", 6)

    # Like marking a habit, this needs no password.
    admin.cookies.clear()
    assert admin.post(f"/api/v1/suggestions/{found['id']}/accept").status_code == 204
    assert [h["name"] for h in board(admin)["habits"]] == ["Read", "Vitamins"]
    assert board(admin)["suggestions"] == []
    assert admin.post(f"/api/v1/suggestions/{found['id']}/accept").status_code == 404


def test_dismissed_suggestions_stay_away(client: TestClient, clock: Clock) -> None:
    client.post("/api/v1/setup", json={**SETUP, "people": []})
    [found] = board(client)["suggestions"]

    assert client.post(f"/api/v1/suggestions/{found['id']}/dismiss").status_code == 204

    assert board(client)["suggestions"] == []


def test_one_encouragement_per_person(admin: TestClient, clock: Clock) -> None:
    add_habit(admin, name="Read", small_step="One page")
    add_habit(admin, name="Walk")
    clock.now += timedelta(days=3)

    habits = board(admin)["habits"]

    assert habits[0]["small_step"] == "One page"
    assert [p["encouragement"] for h in habits for p in h["people"]].count("small_step") == len(
        board(admin)["people"]
    )
