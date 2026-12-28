"""Habits that are part of another one, such as each vitamin in "Take vitamins".

There is only one level: a subtask has no subtasks of its own.
"""

from collections.abc import Iterable, Sequence

from habitboard.core.habits import Checkbox, Habit


def arrange(habits: Iterable[Habit]) -> list[Habit]:
    """Sort habits in the order the household chose, with subtasks right after their parent."""
    ordered = sorted(habits, key=lambda habit: habit.place)
    ids = {habit.id for habit in ordered}
    result = []
    for habit in ordered:
        if habit.parent_id not in ids:
            result += [habit, *(part for part in ordered if part.parent_id == habit.id)]
    return result


def can_be_part_of(habit: Habit, parent: Habit, habits: Sequence[Habit]) -> bool:
    """Whether a habit may become a subtask. `habits` are the active ones.

    Everyone who does the subtask must also do the parent. A parent is done or not, so it cannot
    count.
    """
    return (
        parent.id != habit.id
        and parent.parent_id is None
        and parent.archived_on is None
        and isinstance(parent.rules[-1].goal, Checkbox)
        and parent.owner_id in (None, habit.owner_id)
        and not any(other.parent_id == habit.id for other in habits)
    )
