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
from habitboard.core.subtasks import can_be_part_of
from habitboard.core.timing import WINDOW, Suggestion, place_for, suggest
from habitboard.storage.store import NotAllowedError, NotFoundError, Store

MAX_HISTORY_DAYS = 62
DISMISSED_FOR = timedelta(days=90)
"""How long to wait before making a dismissed suggestion again."""


OPEN = (DayStatus.PENDING, DayStatus.MISSED)


class SetupRequiredError(Exception):
    """The household has not been set up yet."""


@dataclass(frozen=True)
class Move:
    """Make a habit a subtask, or a habit of its own if there is no parent."""

    habit_id: int
    parent_id: int | None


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
        self._linking = Lock()
        """Held while a tap also changes subtasks, or the habit they belong to."""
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
            has_parts: set[int | None] = set()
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
                    if item.due_today:
                        has_parts.add(habit.parent_id)
            mine = _with_one_question(_with_one_encouragement(mine))
            for habit_id, item in zip(habit_ids, mine, strict=True):
                progress[habit_id].append(item)
            # Subtasks count one by one, so the habit they belong to does not count again.
            counted = [
                item for id_, item in zip(habit_ids, mine, strict=True) if id_ not in has_parts
            ]
            summaries.append(_person_today(person, counted, person_streak(history, today)))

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

    def order_habits(self, ids: Sequence[int], move: Move | None = None) -> None:
        """Put habits in this order. Any others, such as those not due today, stay in place.

        One habit can also become a subtask of another, or stop being one.
        """
        current = [habit.id for habit in self.store.habits()]
        if len(set(ids)) != len(ids) or not set(ids) <= set(current):
            raise NotFoundError("one of the habits")
        if move:
            habit = self.store.habit(move.habit_id)
            self.check_parent(habit, move.parent_id)
            self.store.update_habit(replace(habit, parent_id=move.parent_id))
        queue = iter(ids)
        self.store.order_habits([next(queue) if item in ids else item for item in current])
        self.match_parents()
        self.changed()

    def check_parent(self, habit: Habit, parent_id: int | None) -> None:
        """Refuse a parent that a habit cannot be a subtask of."""
        if parent_id is None:
            return
        if not can_be_part_of(habit, self.store.habit(parent_id), self.store.habits()):
            raise NotAllowedError("the habit cannot be a subtask of that one")

    def match_parents(self) -> None:
        """Make habits done today only if their subtasks are, after a change to which those are."""
        today = self.today()
        with self._linking:
            habits = self.store.habits()
            for person in self.store.people():
                for habit in habits:
                    if self._parts(habit, person):
                        self._match_parent(habit, person, today)

    def _match_parent(self, parent: Habit, person: Person, day: date) -> None:
        """Mark a habit done if none of its subtasks are left for a day, and undo it otherwise."""
        own = parent.for_person(person)
        if own is None:
            return
        status = self._statuses(person, day)
        statuses = [status(part) for part in self._parts(parent, person)]
        if any(status in OPEN for status in statuses):
            self.store.set_amount(parent.id, person.id, day, 0, self._now())
        elif DayStatus.DONE in statuses and status(own) in OPEN:
            self.store.set_amount(parent.id, person.id, day, 1, self._now())

    def _parts(self, habit: Habit, person: Person) -> list[Habit]:
        """Return the subtasks a person does."""
        return [
            own
            for part in self.store.habits()
            if part.parent_id == habit.id and (own := part.for_person(person))
        ]

    def _statuses(self, person: Person, day: date) -> Callable[[Habit], DayStatus]:
        """Look up how a person's habits stand on a day, as they are saved now."""
        totals = self.store.daily_totals()
        today = self.today()
        return lambda habit: day_status(
            habit, day, totals.get((habit.id, person.id), Counter()), today
        )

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
        """Mark a habit done, today unless another day is given. Older days need an admin.

        This also marks its subtasks, or the habit it was the last subtask of.
        """
        now = self._now()
        today = self.household().clock.day_of(now)
        day = day or today
        self._check_editable(day, today, is_admin)
        tap = Completion(completion_id, habit_id, person_id, day, now, amount)
        with self._linking:
            saved = self.store.record_all([tap, *self._also_done(tap)])[0]
        self.changed()
        return saved

    def undo(self, completion_id: str, *, is_admin: bool = False) -> Completion:
        completion = self.store.completion(completion_id)
        self._check_editable(completion.habit_day, self.today(), is_admin)
        with self._linking:
            ids = [completion_id, *self._also_undone(completion)]
            cancelled = self.store.cancel_all(ids, self._now())[0]
        self.changed()
        return cancelled

    def _also_done(self, tap: Completion) -> list[Completion]:
        """Return the completions that follow from a new one."""
        habit = self.store.habit(tap.habit_id)
        person = self.store.person(tap.person_id)
        day = tap.habit_day
        own = habit.for_person(person)
        rule = own.rule_on(day) if own else None
        if rule is None or self.store.has_completion(tap.id):
            return []
        totals = self.store.daily_totals()
        before = totals.get((habit.id, person.id), Counter())[day]
        if not before < rule.goal.target <= before + tap.amount:
            return []
        status = self._statuses(person, day)
        linked = [part for part in self._parts(habit, person) if status(part) in OPEN]
        if habit.parent_id is not None:
            parent = self.store.habit(habit.parent_id).for_person(person)
            others = [p for p in self._parts(parent, person) if p.id != habit.id] if parent else []
            if (
                parent
                and status(parent) in OPEN
                and not any(status(other) in OPEN for other in others)
            ):
                linked.append(parent)
        return [
            replace(
                tap,
                id=f"{tap.id}-{item.id}",
                habit_id=item.id,
                amount=found.goal.target - totals.get((item.id, person.id), Counter())[day],
            )
            for item in linked
            if (found := item.rule_on(day))
        ]

    def _also_undone(self, tap: Completion) -> list[str]:
        """Return the completions that no longer hold without this one."""
        if not tap.is_active:
            return []
        habit = self.store.habit(tap.habit_id)
        day = tap.habit_day
        taps = [
            item
            for item in self.store.completions(first=day, last=day)
            if item.person_id == tap.person_id
        ]
        if habit.parent_id is not None:
            rule = habit.rule_on(day)
            left = sum(t.amount for t in taps if t.habit_id == habit.id and t.id != tap.id)
            is_done = rule is not None and left >= rule.goal.target
            return [] if is_done else [t.id for t in taps if t.habit_id == habit.parent_id]
        parts = {part.id for part in self._parts(habit, self.store.person(tap.person_id))}
        own = [item for item in taps if item.habit_id in parts]
        # Leave subtasks that were done before the whole habit was marked.
        linked = [item.id for item in own if item.id == f"{tap.id}-{item.habit_id}"]
        return linked or [item.id for item in own]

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
        with self._linking:
            self.store.set_amount(habit_id, person_id, day, amount, self._now())
            self._match_day(self.store.habit(habit_id), self.store.person(person_id), day)
        self.changed()

    def _match_day(self, habit: Habit, person: Person, day: date) -> None:
        """After a correction, make subtasks match the habit, or the habit its subtasks."""
        if habit.parent_id is not None:
            self._match_parent(self.store.habit(habit.parent_id), person, day)
            return
        status = self._statuses(person, day)
        is_done = status(habit) is DayStatus.DONE
        for part in self._parts(habit, person):
            rule = part.rule_on(day)
            if rule and (not is_done or status(part) in OPEN):
                amount = rule.goal.target if is_done else 0
                self.store.set_amount(part.id, person.id, day, amount, self._now())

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
