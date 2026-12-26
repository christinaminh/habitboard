"""What the board shows and does, combining the core rules with storage."""

import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from threading import Lock

from habitboard.core.days import BACKFILL_DAYS, can_edit
from habitboard.core.habits import Completion, Habit, Rule
from habitboard.core.household import Household, Person
from habitboard.core.screens import Screen
from habitboard.core.streaks import (
    DayStatus,
    Streak,
    day_status,
    days_done_this_week,
    habit_streak,
    is_due_today,
    person_streak,
)
from habitboard.storage.store import NotAllowedError, Store


class SetupRequiredError(Exception):
    """The household has not been set up yet."""


@dataclass(frozen=True)
class PersonToday:
    person: Person
    due: int
    done: int
    streak: Streak


@dataclass(frozen=True)
class HabitToday:
    habit: Habit
    rule: Rule
    amount: int
    status: DayStatus
    due_today: bool
    done_this_week: int
    streak: Streak
    recent: list[tuple[date, DayStatus]]
    """The last 7 days, ending today."""
    completions: list[Completion]
    """Today's completions, oldest first."""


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


class BoardService:
    def __init__(
        self, store: Store, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._store = store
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

    def today(self) -> date:
        return self._household().clock.day_of(self._now())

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
        household = self._household()
        today = household.clock.day_of(self._now())
        people = self._store.people()
        habits = self._store.habits(include_archived=True)
        recorded = self._store.daily_totals()
        totals = {habit.id: recorded.get(habit.id, Counter()) for habit in habits}
        taps = self._store.completions(first=today, last=today)

        visible_owners = {None, *(person.id for person in people)}
        shown = []
        for habit in habits:
            rule = habit.rule_on(today)
            if habit.archived_on or rule is None or habit.owner_id not in visible_owners:
                continue
            days = [today - timedelta(days=n) for n in reversed(range(BACKFILL_DAYS))]
            habit_totals = totals[habit.id]
            shown.append(
                HabitToday(
                    habit,
                    rule,
                    habit_totals[today],
                    day_status(habit, today, habit_totals, today),
                    is_due_today(habit, habit_totals, today),
                    days_done_this_week(habit, habit_totals, today),
                    habit_streak(habit, habit_totals, today),
                    [(day, day_status(habit, day, habit_totals, today)) for day in days],
                    [tap for tap in taps if tap.habit_id == habit.id],
                )
            )
        return Board(
            revision,
            household,
            today,
            household.clock.start_of(today + timedelta(days=1)),
            [
                _person_today(
                    person,
                    [h for h in shown if h.habit.owner_id == person.id],
                    person_streak(
                        [(h, totals[h.id]) for h in habits if h.owner_id == person.id], today
                    ),
                )
                for person in people
            ],
            shown,
            self._store.screens(),
        )

    def complete(
        self,
        completion_id: str,
        habit_id: int,
        person_id: int,
        amount: int = 1,
        day: date | None = None,
    ) -> Completion:
        """Mark a habit done, today unless another recent day is given."""
        now = self._now()
        today = self._household().clock.day_of(now)
        day = day or today
        self._check_editable(day, today)
        saved = self._store.record(Completion(completion_id, habit_id, person_id, day, now, amount))
        self._changed()
        return saved

    def undo(self, completion_id: str) -> Completion:
        completion = self._store.completion(completion_id)
        self._check_editable(completion.habit_day, self.today())
        cancelled = self._store.cancel(completion_id, self._now())
        self._changed()
        return cancelled

    def add_screen(self, name: str, default_person_id: int | None) -> Screen:
        self._household()
        screen = self._store.add_screen(name, default_person_id)
        self._changed()
        return screen

    def _changed(self) -> None:
        with self._lock:
            self._revision += 1
        for listener in self._listeners:
            listener()

    def _household(self) -> Household:
        household = self._store.household()
        if household is None:
            raise SetupRequiredError
        return household

    @staticmethod
    def _check_editable(day: date, today: date) -> None:
        if not can_edit(day, today):
            raise NotAllowedError(f"only today and the last {BACKFILL_DAYS} days can be changed")


def _person_today(person: Person, habits: list[HabitToday], streak: Streak) -> PersonToday:
    due = [h for h in habits if h.due_today]
    return PersonToday(person, len(due), sum(h.status is DayStatus.DONE for h in due), streak)
