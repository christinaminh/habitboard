"""Chooses a kind word for a habit from how it has been going.

The reasons behind each kind are in docs/motivation.md. The wording belongs to the screens.
"""

from datetime import date, timedelta
from enum import StrEnum

from habitboard.core.habits import Habit
from habitboard.core.streaks import Outcome, Totals, periods

STUCK_AFTER = 7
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
    history = periods(habit, totals, today)
    if not history or history[-1].outcome is not Outcome.PENDING or totals.get(today, 0):
        return None
    missed = 0
    done_before = False
    for period in reversed(history[:-1]):
        if period.outcome is Outcome.MET:
            done_before = True
            break
        missed += period.outcome is Outcome.MISSED
    if missed >= STUCK_AFTER:
        return Encouragement.RETHINK
    if missed > 1:
        return Encouragement.SMALL_STEP
    if missed == 1:
        return Encouragement.PICK_UP if done_before else Encouragement.SMALL_STEP
    return Encouragement.NEW if today - habit.started_on < NEW_FOR else None
