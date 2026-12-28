from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import Clock
from tests.api.test_admin import add_habit, board


@pytest.fixture
def vitamins(admin: TestClient) -> list[int]:
    """A habit with three subtasks, the last of which is only for person 1."""
    parent = add_habit(admin, name="Take vitamins")["id"]
    return [
        parent,
        add_habit(admin, name="Vitamin D", parent_id=parent)["id"],
        add_habit(admin, name="Fish oil", parent_id=parent)["id"],
        add_habit(admin, name="Iron", owner_id=1, parent_id=parent)["id"],
    ]


def tap(client: TestClient, habit: int, key: str = "", person: int = 1, **more: Any) -> str:
    body = {"id": key or f"tap-{habit:08}", "habit_id": habit, "person_id": person, **more}
    response = client.post("/api/v1/completions", json=body)
    assert response.status_code == 200, response.text
    return str(response.json()["id"])


def undo(client: TestClient, key: str) -> None:
    assert client.delete(f"/api/v1/completions/{key}").status_code == 200


def done(client: TestClient, person: int = 1) -> list[str]:
    return [
        habit["name"]
        for habit in board(client)["habits"]
        for item in habit["people"]
        if item["person_id"] == person and item["status"] == "done"
    ]


def order(client: TestClient, ids: list[int], habit: int, parent: int | None) -> int:
    move = {"habit_id": habit, "parent_id": parent}
    return client.put("/api/v1/habits/order", json={"ids": ids, "move": move}).status_code


def test_finishing_a_habit_finishes_its_subtasks(admin: TestClient, vitamins: list[int]) -> None:
    tap(admin, vitamins[1])
    assert done(admin) == ["Vitamin D"]

    for _ in range(2):  # Sending it again changes nothing.
        tap(admin, vitamins[0], "tap-everything")
        assert done(admin) == ["Take vitamins", "Vitamin D", "Fish oil", "Iron"]
        assert done(admin, person=2) == []

    # Undoing leaves the one that was done before.
    undo(admin, "tap-everything")
    assert done(admin) == ["Vitamin D"]
    tap(admin, vitamins[0], "tap-everything")
    assert done(admin) == ["Vitamin D"]


def test_the_last_subtask_finishes_the_habit(admin: TestClient, vitamins: list[int]) -> None:
    for habit in vitamins[1:]:
        assert "Take vitamins" not in done(admin)
        tap(admin, habit)
    assert "Take vitamins" in done(admin)
    # Person 2 has no iron.
    tap(admin, vitamins[1], "tap-other-1", person=2)
    tap(admin, vitamins[2], "tap-other-2", person=2)
    assert done(admin, person=2) == ["Take vitamins", "Vitamin D", "Fish oil"]

    undo(admin, f"tap-{vitamins[2]:08}")
    assert done(admin) == ["Vitamin D", "Iron"]
    tap(admin, vitamins[2], "tap-again")
    assert "Take vitamins" in done(admin)

    # Undoing the habit itself undoes all of them.
    [mine] = [p for p in board(admin)["habits"][0]["people"] if p["person_id"] == 1]
    undo(admin, mine["completions"][0]["id"])
    assert done(admin) == []
    assert len(done(admin, person=2)) == 3


def test_a_subtask_can_count(admin: TestClient) -> None:
    parent = add_habit(admin, name="Drink")["id"]
    goal = {"kind": "count", "target": 3, "unit": "glasses"}
    water = add_habit(admin, name="Water", parent_id=parent, goal=goal)["id"]

    tap(admin, water, "tap-water-1")
    tap(admin, parent, "tap-parent")
    assert board(admin)["habits"][1]["people"][0]["amount"] == 3
    undo(admin, "tap-parent")
    assert board(admin)["habits"][1]["people"][0]["amount"] == 1


def test_subtasks_that_are_not_due_are_not_needed(admin: TestClient, clock: Clock) -> None:
    parent = add_habit(admin, name="Take vitamins")["id"]
    today = clock.now.weekday()
    other_day = {"kind": "weekdays", "days": [(today + 1) % 7]}
    daily = add_habit(admin, name="Daily", parent_id=parent)["id"]
    add_habit(admin, name="Weekly", parent_id=parent, schedule=other_day)

    tap(admin, daily)

    assert done(admin) == ["Take vitamins", "Daily"]


def test_subtasks_count_one_by_one(admin: TestClient, vitamins: list[int]) -> None:
    tap(admin, vitamins[1])

    people = board(admin)["people"]
    assert [(p["done_today"], p["due_today"]) for p in people] == [(1, 3), (0, 2)]


def test_correcting_an_earlier_day(admin: TestClient, vitamins: list[int], clock: Clock) -> None:
    day = board(admin)["day"]
    clock.now += timedelta(days=1)

    def correct(habit: int, amount: int) -> list[str]:
        url = f"/api/v1/history/{habit}/1/{day}"
        assert admin.put(url, json={"amount": amount}).status_code == 204
        history = admin.get(f"/api/v1/history?person_id=1&start={day}&end={day}").json()
        return [item["name"] for item in history if item["days"][0]["status"] == "done"]

    assert correct(vitamins[0], 1) == ["Take vitamins", "Vitamin D", "Fish oil", "Iron"]
    assert correct(vitamins[1], 0) == ["Fish oil", "Iron"]
    assert correct(vitamins[1], 1) == ["Take vitamins", "Vitamin D", "Fish oil", "Iron"]
    assert correct(vitamins[0], 0) == []
    # An older tap counts for that day too.
    tap(admin, vitamins[0], "tap-yesterday", day=day)
    assert correct(vitamins[2], 1) == ["Take vitamins", "Vitamin D", "Fish oil", "Iron"]


def test_moving_habits_in_and_out(admin: TestClient) -> None:
    ids = [add_habit(admin, name=name)["id"] for name in ("Vitamins", "Walk", "Fish oil")]
    vitamins, walk, oil = ids
    tap(admin, oil)
    admin.cookies.clear()  # Like changing the order, this needs no password.

    assert order(admin, ids, oil, vitamins) == 204
    habits = board(admin)["habits"]
    assert [(h["name"], h["parent_id"]) for h in habits] == [
        ("Vitamins", None),
        ("Fish oil", vitamins),
        ("Walk", None),
    ]
    assert done(admin) == ["Vitamins", "Fish oil"]  # Nothing is left to do.
    assert order(admin, [vitamins, walk, oil], walk, vitamins) == 204
    assert [h["name"] for h in board(admin)["habits"]] == ["Vitamins", "Walk", "Fish oil"]
    assert done(admin) == ["Fish oil"]

    # One level only, and nothing changes if it is not allowed.
    assert order(admin, ids, vitamins, walk) == 409
    assert order(admin, ids, 99, vitamins) == 404
    assert order(admin, [walk, vitamins, oil], walk, None) == 204
    assert [h["parent_id"] for h in board(admin)["habits"]] == [None, None, vitamins]


def test_editing_and_archiving(admin: TestClient, vitamins: list[int]) -> None:
    def edit(habit: int, **changes: Any) -> int:
        current = next(h for h in admin.get("/api/v1/admin/habits").json() if h["id"] == habit)
        fields = ("name", "icon", "schedule", "goal", "parent_id")
        body = {**{key: current[key] for key in fields}, **changes}
        return admin.put(f"/api/v1/admin/habits/{habit}", json=body).status_code

    parent, first, second, iron = vitamins
    assert edit(parent, goal={"kind": "count", "target": 2, "unit": ""}) == 409
    assert edit(iron, parent_id=None) == 200
    assert edit(iron, parent_id=first) == 409
    tap(admin, first)
    assert admin.post(f"/api/v1/admin/habits/{second}/archive").status_code == 200
    assert done(admin) == ["Take vitamins", "Vitamin D"]

    # Taking the habit off the board keeps its subtasks, also when they come back later.
    assert admin.post(f"/api/v1/admin/habits/{parent}/archive").status_code == 200
    assert admin.post(f"/api/v1/admin/habits/{second}/restore").json()["parent_id"] is None
    assert {h["name"]: h["parent_id"] for h in board(admin)["habits"]} == {
        "Vitamin D": None,
        "Fish oil": None,
        "Iron": None,
    }


def test_export_keeps_subtasks(admin: TestClient, vitamins: list[int]) -> None:
    tap(admin, vitamins[0], "x" * 64)
    before = board(admin)["habits"]
    file = admin.get("/api/v1/admin/export").content

    assert admin.post("/api/v1/admin/import", content=file).status_code == 200

    assert board(admin)["habits"] == before
