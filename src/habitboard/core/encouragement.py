"""Chooses a kind word for a habit from how it has been going.

The reasons behind each kind are in docs/motivation.md. The wording belongs to the screens.
"""

from datetime import date, timedelta
from enum import StrEnum

from habitboard.core.habits import Habit
from habitboard.core.streaks import Outcome, Totals, periods

STUCK_AFTER = 7
ASK_WHY_AFTER = 3
"""Not sooner, because questions get in the way of starting a habit."""
NEW_FOR = timedelta(days=7)


class Encouragement(StrEnum):
    """Listed from the most to the least important to show."""

    PICK_UP = "pick_up"
    """Missed once after being done: a good moment to return."""
    SMALL_STEP = "small_step"
    """Missed several times in a row: doing a little is enough."""
    RETHINK = "rethink"
    """Missed for long: the habit may need another size or time."""
    NEW = "new"
    """Just started."""


def encourage(habit: Habit, totals: Totals, today: date) -> Encouragement | None:
    """Return what to say about a habit that is still to be done today."""
    if not _is_waiting(habit, totals, today):
        return None
    missed, done_before = _last_misses(habit, totals, today)
    if missed >= STUCK_AFTER:
        return Encouragement.RETHINK
    if missed > 1:
        return Encouragement.SMALL_STEP
    if missed == 1:
        return Encouragement.PICK_UP if done_before else Encouragement.SMALL_STEP
    return Encouragement.NEW if today - habit.started_on < NEW_FOR else None


def missed_in_a_row(habit: Habit, totals: Totals, today: date) -> int:
    """Return how often a habit that is still to be done today was missed since it was done."""
    return _last_misses(habit, totals, today)[0] if _is_waiting(habit, totals, today) else 0


def _is_waiting(habit: Habit, totals: Totals, today: date) -> bool:
    history = periods(habit, totals, today)
    return bool(history) and history[-1].outcome is Outcome.PENDING and not totals.get(today, 0)


def _last_misses(habit: Habit, totals: Totals, today: date) -> tuple[int, bool]:
    """Return how often it was missed in a row, and whether it was ever done before that."""
    missed = 0
    for period in reversed(periods(habit, totals, today)[:-1]):
        if period.outcome is Outcome.MET:
            return missed, True
        missed += period.outcome is Outcome.MISSED
    return missed, False
