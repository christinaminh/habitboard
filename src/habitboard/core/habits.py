"""Habits, their schedules and goals, and completions."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import StrEnum

from habitboard.core.household import Person
from habitboard.core.reasons import Topic, find_topic


class TimeOfDay(StrEnum):
    """When a habit is meant to be done. Listed in the order of the day."""

    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    NIGHT = "night"
    ANY = "any"

    @property
    def position(self) -> int:
        return list(TimeOfDay).index(self)


@dataclass(frozen=True)
class Daily:
    """Due every day."""


@dataclass(frozen=True)
class Weekdays:
    """Due on specific weekdays, where Monday is 0."""

    days: frozenset[int]

    def __post_init__(self) -> None:
        if not self.days or not self.days <= set(range(7)):
            raise ValueError("choose at least one weekday from 0 (Monday) to 6 (Sunday)")


@dataclass(frozen=True)
class TimesPerWeek:
    """Due on any `times` days of each week.

    The first day of the week is part of the schedule, so changing the household's locale does not
    regroup past weeks.
    """

    times: int
    week_start: int = 0

    def __post_init__(self) -> None:
        if not 1 <= self.times <= 7:
            raise ValueError("times per week must be from 1 to 7")
        if not 0 <= self.week_start <= 6:
            raise ValueError("the first day of the week must be from 0 (Monday) to 6 (Sunday)")

    def week_of(self, day: date) -> date:
        """Return the first day of the week containing a day."""
        return day - timedelta(days=(day.weekday() - self.week_start) % 7)


@dataclass(frozen=True)
class Paused:
    """Never due, such as while a habit was archived. A pause does not break a streak."""


Schedule = Daily | Weekdays | TimesPerWeek | Paused


@dataclass(frozen=True)
class Checkbox:
    """Done once in a day."""

    @property
    def target(self) -> int:
        return 1


@dataclass(frozen=True)
class Count:
    """Done when the day's amounts add up to the target, such as 8 glasses."""

    target: int
    unit: str = ""

    def __post_init__(self) -> None:
        if self.target < 1:
            raise ValueError("the target must be at least 1")


Goal = Checkbox | Count


@dataclass(frozen=True)
class Rule:
    """A schedule and goal, in force from a day until the next rule."""

    effective_from: date
    schedule: Schedule
    goal: Goal


@dataclass(frozen=True)
class Habit:
    """A habit for one person, or for everyone if `owner_id` is None.

    Everyone does a shared habit themselves, with their own progress and streak.
    """

    id: int
    name: str
    owner_id: int | None
    rules: tuple[Rule, ...]
    icon: str = ""
    sort_order: int = 0
    archived_on: date | None = None
    time_of_day: TimeOfDay = TimeOfDay.ANY
    cue: str = ""
    """What it follows, in the person's own words, such as "After breakfast"."""
    small_step: str = ""
    """The smallest version worth doing on a hard day, such as "One page"."""
    topic: Topic | None = None
    """Which study to show after a miss. None finds it from the name."""
    why: str = ""
    """Why it matters, in the person's own words."""

    def __post_init__(self) -> None:
        starts = [rule.effective_from for rule in self.rules]
        if not starts:
            raise ValueError("a habit needs at least one rule")
        if starts != sorted(set(starts)):
            raise ValueError("rules must be in date order, with one per day")

    @property
    def study_topic(self) -> Topic:
        return self.topic or find_topic(self.name)

    @property
    def day_order(self) -> tuple[int, int, int]:
        """Sorts habits in the order they are done during a day."""
        return self.time_of_day.position, self.sort_order, self.id

    @property
    def is_shared(self) -> bool:
        return self.owner_id is None

    def for_person(self, person: Person) -> "Habit | None":
        """Return the habit as it applies to a person, or None if it never has.

        A shared habit starts on the day they joined, so they have not missed earlier days.
        """
        if self.owner_id not in (None, person.id):
            return None
        joined = person.joined_on
        if self.owner_id is not None or joined is None or joined <= self.started_on:
            return self
        first = self.rule_on(joined)
        if first is None:
            return None
        later = [rule for rule in self.rules if rule.effective_from > joined]
        return replace(self, rules=(replace(first, effective_from=joined), *later))

    @property
    def started_on(self) -> date:
        return self.rules[0].effective_from

    def is_active_on(self, day: date) -> bool:
        return self.started_on <= day and (self.archived_on is None or day <= self.archived_on)

    def stops_on(self, day: date) -> bool:
        """Whether this is the last day before the habit was archived or paused."""
        next_day = day + timedelta(days=1)
        return day == self.archived_on or any(
            rule.effective_from == next_day and isinstance(rule.schedule, Paused)
            for rule in self.rules
        )

    def rule_on(self, day: date) -> Rule | None:
        """Return the rule in force on a day, or None if the habit was not active."""
        if not self.is_active_on(day):
            return None
        return next(rule for rule in reversed(self.rules) if rule.effective_from <= day)


@dataclass(frozen=True)
class Completion:
    """One tap: who did how much of a habit, when, and for which habit day."""

    id: str
    habit_id: int
    person_id: int
    habit_day: date
    completed_at: datetime
    amount: int = 1
    cancelled_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.amount < 1:
            raise ValueError("the amount must be at least 1")
        if self.completed_at.tzinfo is None:
            raise ValueError("the completion time must have a time zone")

    @property
    def is_active(self) -> bool:
        return self.cancelled_at is None


def totals_by_day(completions: Iterable[Completion]) -> Counter[date]:
    """Add up the amounts for each habit day. Pass one person's completions of one habit."""
    totals: Counter[date] = Counter()
    for completion in completions:
        if completion.is_active:
            totals[completion.habit_day] += completion.amount
    return totals
