import json
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import PASSWORD, SETUP, Clock
from tests.unit.test_images import PNG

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


def test_editing_a_habit_needs_no_login(admin: TestClient) -> None:
    habit, old = add_habit(admin)["id"], add_habit(admin)["id"]
    admin.post(f"/api/v1/admin/habits/{old}/archive")
    admin.cookies.clear()

    before = admin.get(f"/api/v1/habits/{habit}").json()
    assert (before["name"], before["archived_on"]) == ("Stretch", None)
    body = {**STRETCH, "name": "Yoga"}
    assert admin.put(f"/api/v1/habits/{habit}", json=body).json()["name"] == "Yoga"
    assert [item["name"] for item in board(admin)["habits"]] == ["Yoga"]

    # Only what is on the board, and nothing else about a habit.
    assert admin.get(f"/api/v1/habits/{old}").status_code == 404
    assert admin.put(f"/api/v1/habits/{old}", json=body).status_code == 404
    assert admin.post("/api/v1/admin/habits", json={**body, "owner_id": None}).status_code == 401
    assert admin.post(f"/api/v1/admin/habits/{habit}/archive").status_code == 401
    # A form on another website cannot send this.
    text = {"Content-Type": "text/plain"}
    response = admin.put(f"/api/v1/habits/{habit}", content=json.dumps(body), headers=text)
    assert response.status_code == 422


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
    assert admin.put(f"/api/v1/habits/{habit['id']}", json=body).status_code == 200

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
    admin.cookies.clear()  # Like marking a habit, this needs no password.
    assert admin.put("/api/v1/habits/order", json=order).status_code == 204
    assert [h["name"] for h in board(admin)["habits"]] == ["Three", "One", "Two"]

    # Habits that a screen does not show stay in place.
    assert admin.put("/api/v1/habits/order", json={"ids": [ids[1], ids[2]]}).status_code == 204
    assert [h["name"] for h in board(admin)["habits"]] == ["Two", "One", "Three"]
    for wrong in ([99], [ids[0], ids[0]]):
        assert admin.put("/api/v1/habits/order", json={"ids": wrong}).status_code == 404


def test_admin_can_fill_in_older_days(admin: TestClient, clock: Clock) -> None:
    habit = add_habit(admin, owner_id=1)
    clock.now += timedelta(days=20)
    # The session has expired, so log in again.
    session = admin.post("/api/v1/session", json={"password": PASSWORD}).json()
    tap = {"id": "tap-00000001", "habit_id": habit["id"], "person_id": 1, "day": "2026-06-11"}

    assert admin.post("/api/v1/completions", json=tap).status_code == 409
    admin.headers["Habitboard-CSRF"] = session["csrf_token"]
    assert admin.post("/api/v1/completions", json=tap).status_code == 200


def test_time_of_day_does_not_change_the_order(admin: TestClient) -> None:
    for name, part in (("Read", "evening"), ("Walk", "any"), ("Stretch", "morning")):
        add_habit(admin, name=name, time_of_day=part, cue=f"Before {name}")

    habits = board(admin)["habits"]
    assert [h["name"] for h in habits] == ["Read", "Walk", "Stretch"]
    assert habits[2]["cue"] == "Before Stretch"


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


def test_every_missed_habit_has_its_reason(admin: TestClient, clock: Clock) -> None:
    add_habit(admin, name="Read")
    add_habit(admin, name="Walk", topic="nature")
    add_habit(admin, name="Walk", topic="none")
    new = board(admin)["habits"]
    clock.now += timedelta(days=1)

    missed = board(admin)["habits"]

    assert not any(p["was_missed"] for h in new for p in h["people"])
    assert all(p["was_missed"] for h in missed for p in h["people"])
    assert [h["study"] and h["study"]["topic"] for h in missed] == ["reading", "nature", None]
    assert missed[0]["study"]["url"].startswith("https://")


def test_each_person_has_their_own_reason(admin: TestClient) -> None:
    ada, bo = (p["id"] for p in board(admin)["people"][:2])
    shared, own = add_habit(admin, name="Read"), add_habit(admin, name="Walk", owner_id=ada)
    admin.cookies.clear()  # Like marking a habit, this needs no password.

    def write(habit: dict[str, Any], person: int, why: str) -> int:
        path = f"/api/v1/habits/{habit['id']}/reasons/{person}"
        return admin.put(path, json={"why": why}).status_code

    assert write(shared, ada, " To unwind ") == write(shared, bo, "To learn") == 204
    assert write(own, bo, "Not mine") == 409
    assert write(own, 99, "Nobody") == write({"id": 99}, ada, "Nothing") == 404
    assert write(own, ada, "x" * 81) == 422
    assert [p["why"] for p in board(admin)["habits"][0]["people"]][:2] == ["To unwind", "To learn"]

    assert write(shared, ada, "") == 204
    assert [p["why"] for p in board(admin)["habits"][0]["people"]][:2] == ["", "To learn"]


def test_asks_for_a_reason_only_after_a_few_misses(admin: TestClient, clock: Clock) -> None:
    ada = board(admin)["people"][0]["id"]
    read, _ = add_habit(admin, name="Read"), add_habit(admin, name="Walk")

    def asked() -> list[str]:
        return [
            h["name"]
            for h in board(admin)["habits"]
            for p in h["people"]
            if p["person_id"] == ada and p["ask_why"]
        ]

    clock.now += timedelta(days=2)
    assert asked() == []
    clock.now += timedelta(days=1)
    assert asked() == ["Read"]  # One at a time

    admin.put(f"/api/v1/habits/{read['id']}/reasons/{ada}", json={"why": "To unwind"})
    assert asked() == ["Walk"]


def test_the_form_can_look_up_a_study(admin: TestClient) -> None:
    body = admin.post("/api/v1/studies", json={"name": "Drink water"}).json()

    assert body["found"] == "water"
    assert "none" not in [study["topic"] for study in body["studies"]]


def names(client: TestClient) -> list[str]:
    return [p["name"] for p in board(client)["people"]]


def test_adding_changing_and_ordering_people(admin: TestClient, clock: Clock) -> None:
    add_habit(admin)
    clock.now += timedelta(days=3)

    kit = admin.post("/api/v1/admin/people", json={"name": "Kit", "color": "#6D3FB0"}).json()

    assert (kit["color"], names(admin)) == ("#6d3fb0", ["Ada", "Bo", "Kit"])
    # Shared habits apply to someone new from today, so nothing counts as missed.
    [progress] = [p for p in board(admin)["habits"][0]["people"] if p["person_id"] == kit["id"]]
    assert "missed" not in str(progress["recent"])

    body = {"name": "Kitty", "color": "#6d3fb0", "avatar": {"kind": "emoji", "value": "\U0001f419"}}
    assert admin.put(f"/api/v1/admin/people/{kit['id']}", json=body).status_code == 200
    ids = [p["id"] for p in board(admin)["people"]]
    assert admin.put("/api/v1/admin/people/order", json={"ids": ids[::-1]}).status_code == 204
    assert names(admin) == ["Kitty", "Bo", "Ada"]


def test_archived_people_keep_their_habits_and_return_without_misses(
    admin: TestClient, clock: Clock
) -> None:
    add_habit(admin, name="Own", owner_id=1)
    add_habit(admin, name="Shared")
    screen = admin.post("/api/v1/screens", json={"name": "Hall", "default_person_id": 1}).json()
    assert screen["default_person_id"] == 1

    assert admin.post("/api/v1/admin/people/1/archive").json()["archived"]
    assert names(admin) == ["Bo"]
    assert [h["name"] for h in board(admin)["habits"]] == ["Shared"]
    assert board(admin)["screens"][0]["default_person_id"] is None
    assert admin.post("/api/v1/admin/people/2/archive").status_code == 409  # Someone must remain

    clock.now += timedelta(days=5)
    assert not admin.post("/api/v1/admin/people/1/restore").json()["archived"]
    habits = board(admin)["habits"]
    assert [h["name"] for h in habits] == ["Own", "Shared"]
    recent = [d["status"] for h in habits for d in h["people"][0]["recent"]]
    assert "missed" not in recent


def test_pictures_are_checked_and_removed_when_unused(admin: TestClient) -> None:
    upload = {"content": PNG, "headers": {"Content-Type": "image/png"}}
    image = admin.post("/api/v1/admin/images", **upload).json()["id"]  # type: ignore[arg-type]
    body = {"name": "Ada", "color": "#0f766e", "avatar": {"kind": "image", "value": image}}
    assert admin.put("/api/v1/admin/people/1", json=body).status_code == 200

    shown = admin.get(f"/avatars/{image}.png")
    assert (shown.content, shown.headers["Content-Type"]) == (PNG, "image/png")

    assert admin.post("/api/v1/admin/images", content=b"<svg/>").json()["error"] == "bad_image"
    assert admin.post("/api/v1/admin/images", content=bytes(400_000)).status_code == 400

    body["avatar"] = {"kind": "initial"}
    admin.put("/api/v1/admin/people/1", json=body)
    assert admin.get(f"/avatars/{image}.png").status_code == 404
    body["avatar"] = {"kind": "image", "value": image}
    assert admin.put("/api/v1/admin/people/1", json=body).status_code == 404


def test_changing_and_removing_screens(admin: TestClient) -> None:
    screen = admin.post("/api/v1/screens", json={"name": "Hall"}).json()
    url = f"/api/v1/admin/screens/{screen['id']}"
    night = {"mode": "off", "starts_at": "21:30:00", "ends_at": "06:00:00"}
    body = {"name": "Landing", "default_person_id": 2, "idle_seconds": 30, "night": night}

    assert admin.put(url, json=body).status_code == 204
    assert board(admin)["screens"] == [{"id": screen["id"], "slug": "hall", **body}]
    assert admin.put(url, json={**body, "default_person_id": 99}).status_code == 404
    assert admin.put(url, json={**body, "idle_seconds": 1}).status_code == 422
    assert admin.put(url, json={**body, "night": {**night, "mode": "x"}}).status_code == 422

    assert admin.delete(url).status_code == 204
    assert board(admin)["screens"] == []
    assert admin.delete(url).status_code == 404


def test_changing_the_household(admin: TestClient) -> None:
    body = {**board(admin)["household"], "name": "Cabin", "day_reset": "04:30:00"}

    assert admin.put("/api/v1/admin/household", json=body).status_code == 200

    assert board(admin)["household"] == body
    assert admin.put("/api/v1/admin/household", json={**body, "time_zone": "x"}).status_code == 422


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "people"),
        ("POST", "people"),
        ("POST", "people/1/archive"),
        ("POST", "images"),
        ("PUT", "household"),
        ("GET", "export"),
        ("POST", "import"),
        ("DELETE", "screens/1"),
    ],
)
def test_managing_needs_a_login(admin: TestClient, method: str, path: str) -> None:
    admin.cookies.clear()

    assert admin.request(method, f"/api/v1/admin/{path}").status_code == 401


def test_export_and_import(admin: TestClient) -> None:
    add_habit(admin)
    file = admin.get("/api/v1/admin/export")
    assert file.headers["Content-Disposition"].endswith('.json"')
    add_habit(admin, name="Later")

    result = admin.post("/api/v1/admin/import", content=file.content)

    assert (result.status_code, result.json()["habits"]) == (200, 1)
    assert [h["name"] for h in board(admin)["habits"]] == ["Stretch"]
    assert admin.get("/api/v1/admin/habits").status_code == 200  # Still logged in
    assert admin.post("/api/v1/admin/import", content=b"{}").json()["error"] == "bad_export"


def test_qr_code_for_setup_on_a_phone(client: TestClient) -> None:
    response = client.get("/api/v1/setup/qr.svg")

    assert response.headers["content-type"] == "image/svg+xml"
    assert response.text.startswith("<svg")
