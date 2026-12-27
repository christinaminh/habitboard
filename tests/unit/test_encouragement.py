from datetime import date, timedelta

import pytest

from habitboard.core.encouragement import encourage, missed_in_a_row
from habitboard.core.habits import Checkbox, Count, Daily, Goal, Habit, Rule, Schedule, TimesPerWeek

START = date(2026, 6, 1)  # A Monday


def said(
    done: set[int], today: int, schedule: Schedule | None = None, goal: Goal | None = None
) -> str | None:
    habit = Habit(1, "Read", 1, (Rule(START, schedule or Daily(), goal or Checkbox()),))
    totals = {START + timedelta(days=n): 1 for n in done}
    return encourage(habit, totals, START + timedelta(days=today))


@pytest.mark.parametrize(
    ("done", "today", "expected"),
    [
        (set(range(10)), 10, None),  # Going well
        (set(range(9)), 10, "pick_up"),
        (set(range(8)), 10, "small_step"),
        (set(range(3)), 9, "small_step"),
        (set(range(3)), 10, "rethink"),
        (set(), 0, "new"),
        ({0, 1}, 2, "new"),
        (set(), 1, "small_step"),
        ({*range(9), 10}, 10, None),  # Already done today
    ],
)
def test_message_fits_how_it_is_going(done: set[int], today: int, expected: str | None) -> None:
    assert said(done, today) == expected


def test_no_message_once_a_count_is_started() -> None:
    assert said({10}, 10, goal=Count(8, "glasses")) is None


def test_weekly_habits_look_at_whole_weeks() -> None:
    assert said({0, 1}, 9, TimesPerWeek(2)) is None
    assert said({0, 1}, 16, TimesPerWeek(2)) == "pick_up"
    assert said({0, 1}, 23, TimesPerWeek(2)) == "small_step"


@pytest.mark.parametrize(
    ("done", "today", "expected"),
    [
        (set(range(10)), 10, 0),
        (set(range(9)), 10, 1),
        ({0}, 10, 9),
        (set(), 0, 0),  # New
        ({*range(5), 10}, 10, 0),  # Done today
    ],
)
def test_missed_in_a_row(done: set[int], today: int, expected: int) -> None:
    habit = Habit(1, "Read", 1, (Rule(START, Daily(), Checkbox()),))
    totals = {START + timedelta(days=n): 1 for n in done}

    assert missed_in_a_row(habit, totals, START + timedelta(days=today)) == expected
