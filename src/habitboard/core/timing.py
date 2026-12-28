"""Learns when habits are really done, and suggests a better order for the day."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from habitboard.core.days import DayClock
from habitboard.core.habits import Checkbox, Completion, Habit, TimeOfDay

WINDOW = timedelta(days=28)
"""How far back to look, so suggestions follow a routine that changes."""
MIN_DAYS = 5
MIN_SHARE = 0.75
CATCH_UP_HABITS = 3
CATCH_UP_GAP = timedelta(minutes=2)

_STARTS = ((21, TimeOfDay.NIGHT), (17, TimeOfDay.EVENING), (12, TimeOfDay.AFTERNOON))


@dataclass(frozen=True)
class Suggestion:
    """Move a habit to another time of day, or before another habit."""

    habit_id: int
    time_of_day: TimeOfDay
    days: int
    """How many of `of_days` days show the pattern."""
    of_days: int
    before_id: int | None = None

    @property
    def key(self) -> str:
        """Names the suggestion, so that it can be accepted or dismissed."""
        what = self.time_of_day if self.before_id is None else f"before-{self.before_id}"
        return f"{self.habit_id}-{what}"


def time_of_day(moment: datetime, clock: DayClock) -> TimeOfDay:
    """Return the part of the day a moment falls in. After midnight is still night."""
    local = moment.astimezone(clock.time_zone)
    if local.date() > clock.day_of(moment):
        return TimeOfDay.NIGHT
    return next((part for hour, part in _STARTS if local.hour >= hour), TimeOfDay.MORNING)


def suggest(
    habits: Sequence[Habit], completions: Iterable[Completion], clock: DayClock, today: date
) -> list[Suggestion]:
    """Compare the order of habits with when they were marked done.

    `habits` are the active ones in board order. Counts are left out, because they are spread over
    the day, and subtasks because they stay with their parent.
    """
    parts = {habit.id for habit in habits if habit.parent_id is not None}
    simple = [h for h in habits if isinstance(h.rules[-1].goal, Checkbox) and h.id not in parts]
    times = _times((item for item in completions if item.habit_id not in parts), clock, today)
    moves = [move for habit in simple if (move := _better_time(habit, times, clock))]
    moving = {move.habit_id for move in moves}
    settled = [habit for habit in simple if habit.id not in moving]
    for index, habit in enumerate(settled):
        if move := _better_place(habit, settled[:index], times):
            moves.append(move)
    return moves


def place_for(habits: Sequence[Habit], part: TimeOfDay) -> int:
    """Return where a habit done at a time of day fits best among others in board order."""
    timed = [(n, h.time_of_day.position) for n, h in enumerate(habits) if h.time_of_day != "any"]
    if earlier := [n for n, position in timed if position <= part.position]:
        return earlier[-1] + 1
    if part is TimeOfDay.MORNING:
        return 0
    return timed[0][0] if timed else len(habits)


Times = Mapping[int, Mapping[tuple[int, date], datetime]]
"""For each habit, when each person marked it done on each day."""


def _times(completions: Iterable[Completion], clock: DayClock, today: date) -> Times:
    by_person: dict[int, list[Completion]] = defaultdict(list)
    for item in completions:
        filled_in_later = clock.day_of(item.completed_at) != item.habit_day
        if item.is_active and not filled_in_later and item.habit_day > today - WINDOW:
            by_person[item.person_id].append(item)
    times: dict[int, dict[tuple[int, date], datetime]] = defaultdict(dict)
    for person_id, items in by_person.items():
        for item in _without_catching_up(items):
            times[item.habit_id].setdefault((person_id, item.habit_day), item.completed_at)
    return times


def _without_catching_up(items: list[Completion]) -> list[Completion]:
    """Leave out several habits marked in one go, which says little about when they were done."""
    kept: list[Completion] = []
    group: list[Completion] = []
    for item in sorted(items, key=lambda c: c.completed_at):
        if group and item.completed_at - group[-1].completed_at > CATCH_UP_GAP:
            kept += _unless_catching_up(group)
            group = []
        group.append(item)
    return kept + _unless_catching_up(group)


def _unless_catching_up(group: list[Completion]) -> list[Completion]:
    return [] if len({item.habit_id for item in group}) >= CATCH_UP_HABITS else group


def _better_time(habit: Habit, times: Times, clock: DayClock) -> Suggestion | None:
    parts = Counter(time_of_day(moment, clock) for moment in times.get(habit.id, {}).values())
    total = parts.total()
    if not total:
        return None
    [(part, count)] = parts.most_common(1)
    if part is habit.time_of_day or not _is_pattern(count, total):
        return None
    return Suggestion(habit.id, part, count, total)


def _better_place(habit: Habit, above: Sequence[Habit], times: Times) -> Suggestion | None:
    """Suggest moving a habit up to the first one it is usually done before."""
    own = times.get(habit.id, {})
    best = None
    for other in reversed(above):
        theirs = times.get(other.id, {})
        both = own.keys() & theirs.keys()
        earlier = sum(own[key] < theirs[key] for key in both)
        if _is_pattern(earlier, len(both)):
            best = Suggestion(habit.id, habit.time_of_day, earlier, len(both), other.id)
        elif _is_pattern(len(both) - earlier, len(both)):
            break  # It is done after this one, so it cannot move higher.
    return best


def _is_pattern(count: int, total: int) -> bool:
    return total >= MIN_DAYS and count / total >= MIN_SHARE
