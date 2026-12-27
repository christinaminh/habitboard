"""What the board shows and does, combining the core rules with storage."""

import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from threading import Lock

from habitboard.core.days import BACKFILL_DAYS, can_edit
from habitboard.core.encouragement import ASK_WHY_AFTER, Encouragement, encourage, missed_in_a_row
from habitboard.core.habits import Completion, Habit, Paused, Rule
from habitboard.core.household import Household, Person
from habitboard.core.screens import Screen
from habitboard.core.streaks import (
    Consistency,
    DayStatus,
    Streak,
    consistency,
    day_status,
    days_done_this_week,
    habit_streak,
    is_due_today,
    person_streak,
)
from habitboard.core.timing import WINDOW, Suggestion, place_for, suggest
from habitboard.storage.store import NotAllowedError, NotFoundError, Store

MAX_HISTORY_DAYS = 62
DISMISSED_FOR = timedelta(days=90)
"""How long to wait before making a dismissed suggestion again."""


class SetupRequiredError(Exception):
    """The household has not been set up yet."""


@dataclass(frozen=True)
class PersonToday:
    person: Person
    due: int
    done: int
    streak: Streak


@dataclass(frozen=True)
class Progress:
    """How one person is doing with a habit."""

    person_id: int
    amount: int
    status: DayStatus
    due_today: bool
    done_this_week: int
    streak: Streak
    consistency: Consistency
    encouragement: Encouragement | None
    """Set for at most one habit per person, so that it stays welcome."""
    was_missed: bool
    """Still to be done today, and missed the last time."""
    why: str
    """Why the habit matters to them, in their own words."""
    ask_why: bool
    """Missed a few times in a row without a reason. Set for at most one habit per person."""
    recent: list[tuple[date, DayStatus]]
    """The last 7 days, ending today."""
    completions: list[Completion]
    """Today's completions, oldest first."""


@dataclass(frozen=True)
class HabitToday:
    habit: Habit
    rule: Rule
    people: list[Progress]
    """Everyone who does the habit: its owner, or each person if it is shared."""


@dataclass(frozen=True)
class HistoryDay:
    day: date
    status: DayStatus
    amount: int
    can_edit: bool


@dataclass(frozen=True)
class HabitHistory:
    habit: Habit
    streak: Streak
    consistency: Consistency
    days: list[HistoryDay]


@dataclass(frozen=True)
class Board:
    revision: int
    """Goes up with every change, including when the day resets."""
    household: Household
    day: date
    day_ends_at: datetime
    people: list[PersonToday]
    habits: list[HabitToday]
    screens: list[Screen]
    suggestions: list[Suggestion]


class BoardService:
    def __init__(
        self, store: Store, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self.store = store
        self._now = now
        # Starting from the time keeps revisions going up after a restart.
        self._revision = time.time_ns() // 1000
        self._board: Board | None = None
        self._lock = Lock()
        self._listeners: list[Callable[[], None]] = []

    def on_change(self, listener: Callable[[], None]) -> None:
        """Call a function after every change, on the thread that made it."""
        self._listeners.append(listener)

    @property
    def revision(self) -> int:
        return self._revision

    def now(self) -> datetime:
        return self._now()

    def today(self) -> date:
        return self.household().clock.day_of(self._now())

    def board(self) -> Board:
        """Return today's board, rebuilt only after a change or when the day resets."""
        with self._lock:
            if self._board and self._board.revision == self._revision:
                if self._now() < self._board.day_ends_at:
                    return self._board
                self._revision += 1
            # Read first: a change made while building then leaves this board out of date.
            revision = self._revision
            self._board = self._build(revision)
            return self._board

    def _build(self, revision: int) -> Board:
        household = self.household()
        today = household.clock.day_of(self._now())
        people = self.store.people()
        habits = self.store.habits(include_archived=True)
        totals = self.store.daily_totals()
        reasons = self.store.reasons()
        taps: dict[tuple[int, int], list[Completion]] = {}
        for tap in self.store.completions(first=today, last=today):
            taps.setdefault((tap.habit_id, tap.person_id), []).append(tap)

        progress: dict[int, list[Progress]] = {habit.id: [] for habit in habits}
        summaries = []
        for person in people:
            history = []
            mine = []
            habit_ids = []
            for habit in habits:
                own = habit.for_person(person)
                if own is None:
                    continue
                key = (habit.id, person.id)
                own_totals = totals.get(key, Counter())
                history.append((own, own_totals))
                if not habit.archived_on and own.is_active_on(today):
                    why = reasons.get(key, "")
                    item = _progress(own, person, own_totals, taps.get(key, []), today, why)
                    mine.append(item)
                    habit_ids.append(habit.id)
            mine = _with_one_question(_with_one_encouragement(mine))
            for habit_id, item in zip(habit_ids, mine, strict=True):
                progress[habit_id].append(item)
            summaries.append(_person_today(person, mine, person_streak(history, today)))

        shown = []
        for habit in habits:
            rule = habit.rule_on(today)
            if rule and progress[habit.id]:
                shown.append(HabitToday(habit, rule, progress[habit.id]))
        return Board(
            revision,
            household,
            today,
            household.clock.start_of(today + timedelta(days=1)),
            summaries,
            shown,
            self.store.screens(),
            self._suggestions([item.habit for item in shown], household, today),
        )

    def _suggestions(
        self, habits: list[Habit], household: Household, today: date
    ) -> list[Suggestion]:
        dismissed = self.store.dismissed_suggestions(today - DISMISSED_FOR)
        completions = self.store.completions(first=today - WINDOW, last=today)
        found = suggest(habits, completions, household.clock, today)
        return [item for item in found if item.key not in dismissed]

    def order_habits(self, ids: Sequence[int]) -> None:
        """Put habits in this order. Any others, such as those not due today, stay in place."""
        current = [habit.id for habit in self.store.habits()]
        if len(set(ids)) != len(ids) or not set(ids) <= set(current):
            raise NotFoundError("one of the habits")
        queue = iter(ids)
        self.store.order_habits([next(queue) if item in ids else item for item in current])
        self.changed()

    def accept_suggestion(self, key: str) -> None:
        """Move a habit as suggested."""
        item = self._suggestion(key)
        habits = self.store.habits()
        habit = next(h for h in habits if h.id == item.habit_id)
        others = [h for h in habits if h.id != habit.id]
        if item.before_id is None:
            self.store.update_habit(replace(habit, time_of_day=item.time_of_day))
            others.insert(place_for(others, item.time_of_day), habit)
        else:
            place = next(n for n, other in enumerate(others) if other.id == item.before_id)
            others.insert(place, habit)
        self.store.order_habits([h.id for h in others])
        self.changed()

    def dismiss_suggestion(self, key: str) -> None:
        self.store.dismiss_suggestion(self._suggestion(key).key, self.today())
        self.changed()

    def _suggestion(self, key: str) -> Suggestion:
        for item in self.board().suggestions:
            if item.key == key:
                return item
        raise NotFoundError(f"suggestion {key}")

    def complete(
        self,
        completion_id: str,
        habit_id: int,
        person_id: int,
        amount: int = 1,
        day: date | None = None,
        *,
        is_admin: bool = False,
    ) -> Completion:
        """Mark a habit done, today unless another day is given. Older days need an admin."""
        now = self._now()
        today = self.household().clock.day_of(now)
        day = day or today
        self._check_editable(day, today, is_admin)
        saved = self.store.record(Completion(completion_id, habit_id, person_id, day, now, amount))
        self.changed()
        return saved

    def undo(self, completion_id: str, *, is_admin: bool = False) -> Completion:
        completion = self.store.completion(completion_id)
        self._check_editable(completion.habit_day, self.today(), is_admin)
        cancelled = self.store.cancel(completion_id, self._now())
        self.changed()
        return cancelled

    def history(
        self, person_id: int, start: date, end: date, *, is_admin: bool = False
    ) -> list[HabitHistory]:
        """Return a person's days from `start` to `end`, for every habit they had then."""
        if not 0 <= (end - start).days < MAX_HISTORY_DAYS:
            raise NotAllowedError(f"choose from 1 to {MAX_HISTORY_DAYS} days")
        today = self.today()
        person = self.store.person(person_id)
        totals = self.store.daily_totals()
        days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
        result = []
        for habit in self.store.habits(include_archived=True):
            own = habit.for_person(person)
            if own is None or not any(own.is_active_on(day) for day in days):
                continue
            mine = totals.get((habit.id, person.id), Counter())
            result.append(
                HabitHistory(
                    own,
                    habit_streak(own, mine, today),
                    consistency(own, mine, today),
                    [
                        HistoryDay(
                            day,
                            day_status(own, day, mine, today),
                            mine[day],
                            _is_open(own, day)
                            and person.archived_at is None
                            and can_edit(day, today, is_admin=is_admin),
                        )
                        for day in days
                    ],
                )
            )
        return result

    def set_amount(
        self, habit_id: int, person_id: int, day: date, amount: int, *, is_admin: bool = False
    ) -> None:
        """Correct how much was done on a day. Older days need an admin."""
        self._check_editable(day, self.today(), is_admin)
        self.store.set_amount(habit_id, person_id, day, amount, self._now())
        self.changed()

    def set_reason(self, habit_id: int, person_id: int, why: str) -> None:
        """Save why a habit matters to someone, or remove it if `why` is empty."""
        self.store.set_reason(habit_id, person_id, why)
        self.changed()

    def add_screen(self, name: str, default_person_id: int | None) -> Screen:
        self.household()
        screen = self.store.add_screen(name, default_person_id)
        self.changed()
        return screen

    def changed(self) -> None:
        """Tell every screen that the household's data changed."""
        with self._lock:
            self._revision += 1
        for listener in self._listeners:
            listener()

    def household(self) -> Household:
        household = self.store.household()
        if household is None:
            raise SetupRequiredError
        return household

    @staticmethod
    def _check_editable(day: date, today: date, is_admin: bool) -> None:
        if not can_edit(day, today, is_admin=is_admin):
            raise NotAllowedError(f"only today and the last {BACKFILL_DAYS} days can be changed")


def _is_open(habit: Habit, day: date) -> bool:
    rule = habit.rule_on(day)
    return rule is not None and not isinstance(rule.schedule, Paused)


def _progress(
    habit: Habit,
    person: Person,
    totals: Counter[date],
    taps: list[Completion],
    today: date,
    why: str,
) -> Progress:
    days = [today - timedelta(days=n) for n in reversed(range(BACKFILL_DAYS))]
    missed = missed_in_a_row(habit, totals, today)
    return Progress(
        person.id,
        totals[today],
        day_status(habit, today, totals, today),
        is_due_today(habit, totals, today),
        days_done_this_week(habit, totals, today),
        habit_streak(habit, totals, today),
        consistency(habit, totals, today),
        encourage(habit, totals, today),
        missed > 0,
        why,
        missed >= ASK_WHY_AFTER and not why,
        [(day, day_status(habit, day, totals, today)) for day in days],
        taps,
    )


def _with_one_encouragement(habits: list[Progress]) -> list[Progress]:
    order = list(Encouragement)
    kinds = [order.index(item.encouragement) for item in habits if item.encouragement]
    if not kinds:
        return habits
    best = order[min(kinds)]
    chosen = next(n for n, item in enumerate(habits) if item.encouragement is best)
    return [
        item if n == chosen else replace(item, encouragement=None) for n, item in enumerate(habits)
    ]


def _with_one_question(habits: list[Progress]) -> list[Progress]:
    first = next((n for n, item in enumerate(habits) if item.ask_why), None)
    return [replace(item, ask_why=n == first) for n, item in enumerate(habits)]


def _person_today(person: Person, habits: list[Progress], streak: Streak) -> PersonToday:
    due = [item for item in habits if item.due_today]
    done = sum(item.status is DayStatus.DONE for item in due)
    return PersonToday(person, len(due), done, streak)
