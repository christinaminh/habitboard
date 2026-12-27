from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from habitboard.core.days import DayClock
from habitboard.core.habits import Checkbox, Completion, Count, Daily, Goal, Habit, Rule, TimeOfDay
from habitboard.core.timing import Suggestion, place_for, suggest, time_of_day

CLOCK = DayClock(ZoneInfo("UTC"))
TODAY = date(2026, 6, 30)


def habit(number: int, part: TimeOfDay, goal: Goal | None = None) -> Habit:
    rule = Rule(TODAY - timedelta(days=60), Daily(), goal or Checkbox())
    return Habit(number, f"Habit {number}", None, (rule,), time_of_day=part, sort_order=number)


def tap(number: int, days_ago: int, hour: int, minute: int = 0, person: int = 1) -> Completion:
    """Mark a habit done. Hours past 24 are after midnight on the same habit day."""
    day = TODAY - timedelta(days=days_ago)
    at = datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(hours=hour, minutes=minute)
    return Completion(f"{number}-{day}-{person}-{hour}-{minute}", number, person, day, at)


@pytest.mark.parametrize(
    ("hour", "part"),
    [
        (3, "morning"),
        (11, "morning"),
        (12, "afternoon"),
        (17, "evening"),
        (21, "night"),
        (26, "night"),
    ],
)
def test_parts_of_the_day(hour: int, part: str) -> None:
    assert time_of_day(tap(1, 0, hour).completed_at, CLOCK) == part


def test_habit_always_done_at_night_moves_there() -> None:
    vitamins = habit(1, TimeOfDay.MORNING)
    taps = [tap(1, n, 22) for n in range(8)] + [tap(1, 8, 25), tap(1, 9, 8)]

    assert suggest([vitamins], taps, CLOCK, TODAY) == [Suggestion(1, TimeOfDay.NIGHT, 9, 10)]


@pytest.mark.parametrize(
    "taps",
    [
        [tap(1, n, 22) for n in range(4)],  # Too few days
        [tap(1, n, 22 if n % 2 else 8) for n in range(10)],  # No clear time
        [tap(1, n, 22) for n in range(30, 40)],  # Too long ago
        [tap(1, n, 24 * 2 + 10) for n in range(2, 10)],  # Filled in days later
    ],
)
def test_no_suggestion_without_a_clear_recent_pattern(taps: list[Completion]) -> None:
    assert suggest([habit(1, TimeOfDay.EVENING)], taps, CLOCK, TODAY) == []


def test_marking_everything_at_once_says_nothing_about_when() -> None:
    habits = [habit(n, TimeOfDay.MORNING) for n in (1, 2, 3)]
    taps = [tap(h.id, n, 22, h.id - 1) for h in habits for n in range(10)]

    assert suggest(habits, taps, CLOCK, TODAY) == []


def test_counts_are_left_alone() -> None:
    water = habit(1, TimeOfDay.MORNING, Count(8, "glasses"))

    assert suggest([water], [tap(1, n, 22) for n in range(10)], CLOCK, TODAY) == []


def test_habit_moves_above_those_it_is_done_before() -> None:
    habits = [habit(n, TimeOfDay.MORNING) for n in (1, 2, 3, 4)]
    minutes = {1: 0, 2: 20, 3: 30, 4: 10}
    taps = [tap(number, n, 8, minutes[number]) for number in minutes for n in range(6)]

    assert suggest(habits, taps, CLOCK, TODAY) == [Suggestion(4, TimeOfDay.MORNING, 6, 6, 2)]


def test_order_compares_the_same_person_and_day() -> None:
    habits = [habit(1, TimeOfDay.MORNING), habit(2, TimeOfDay.MORNING)]
    taps = [tap(1, n, 9, person=1) for n in range(6)] + [tap(2, n, 8, person=2) for n in range(6)]

    assert suggest(habits, taps, CLOCK, TODAY) == []


def test_order_is_compared_across_times_of_day() -> None:
    habits = [habit(1, TimeOfDay.NIGHT), habit(2, TimeOfDay.ANY)]
    taps = [tap(1, n, 22) for n in range(6)] + [tap(2, n, 21, 30) for n in range(4)]
    taps += [tap(2, n, 9) for n in range(4, 6)]  # No clear time, but always first

    assert suggest(habits, taps, CLOCK, TODAY) == [Suggestion(2, TimeOfDay.ANY, 6, 6, 1)]


@pytest.mark.parametrize(
    ("board", "part", "place"),
    [
        ("any any night", "morning", 0),
        ("morning any night", "morning", 1),
        ("any morning any night", "evening", 2),
        ("any any night", "evening", 2),
        ("any any", "night", 2),
        ("any night any", "night", 2),
    ],
)
def test_place_that_fits_a_time_of_day(board: str, part: str, place: int) -> None:
    habits = [habit(n, TimeOfDay(name)) for n, name in enumerate(board.split())]

    assert place_for(habits, TimeOfDay(part)) == place
