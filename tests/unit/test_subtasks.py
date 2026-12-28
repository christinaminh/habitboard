from datetime import date
from typing import Any

import pytest

from habitboard.core.habits import Checkbox, Count, Daily, Goal, Habit, Rule
from habitboard.core.subtasks import arrange, can_be_part_of


def habit(number: int, goal: Goal | None = None, owner: int | None = None, **more: Any) -> Habit:
    rule = Rule(date(2026, 6, 1), Daily(), goal or Checkbox())
    return Habit(number, f"Habit {number}", owner, (rule,), **more)


def test_subtasks_follow_their_parent() -> None:
    habits = [
        habit(1, sort_order=0, parent_id=3),
        habit(2, sort_order=1),
        habit(3, sort_order=2),
        habit(4, sort_order=3),
        habit(5, sort_order=4, parent_id=3),
        habit(6, sort_order=5, parent_id=99),  # Its parent is not in the list.
    ]

    assert [item.id for item in arrange(habits)] == [2, 3, 1, 5, 4, 6]


@pytest.mark.parametrize(
    ("child", "parent", "allowed"),
    [
        (habit(1), habit(2), True),
        (habit(1, Count(8)), habit(2), True),
        (habit(1, owner=1), habit(2), True),
        (habit(1, owner=1), habit(2, owner=1), True),
        (habit(1), habit(1), False),
        (habit(1), habit(2, owner=1), False),
        (habit(1, owner=1), habit(2, owner=2), False),
        (habit(1), habit(2, Count(8)), False),
        (habit(1), habit(2, parent_id=5), False),
        (habit(1), habit(2, archived_on=date(2026, 6, 2)), False),
        (habit(3), habit(2), False),  # It has a subtask itself.
    ],
)
def test_what_can_be_a_subtask(child: Habit, parent: Habit, allowed: bool) -> None:
    others = [child, parent, habit(4, parent_id=3)]

    assert can_be_part_of(child, parent, others) is allowed
