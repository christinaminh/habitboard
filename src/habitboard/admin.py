"""Changes that need the admin password. Every one reaches the screens through the board."""

from collections.abc import Sequence
from dataclasses import replace

from habitboard.auth import hash_password
from habitboard.core.habits import Goal, Habit, Rule, Schedule, TimeOfDay, TimesPerWeek
from habitboard.core.household import Household, Person
from habitboard.demo import load_demo
from habitboard.service import BoardService
from habitboard.storage.store import NotAllowedError, Store


class AdminService:
    def __init__(self, store: Store, board: BoardService) -> None:
        self._store = store
        self._board = board

    # Setup

    def needs_setup(self) -> bool:
        return self._store.household() is None

    def set_up(self, household: Household, password: str, people: Sequence[Person]) -> None:
        """Create the household. With no people, it gets the made-up ones from the demo."""
        if not self.needs_setup():
            raise NotAllowedError("the household is already set up")
        today = household.clock.day_of(self._board.now())
        password_hash = hash_password(password)
        if people:
            joined = [replace(person, joined_on=today) for person in people]
            self._store.set_up(household, password_hash, joined)
        else:
            self._store.set_up(household, password_hash, [])
            load_demo(self._store, self._board.now(), household)
        self._board.changed()

    # Habits

    def habits(self) -> list[Habit]:
        return self._store.habits(include_archived=True)

    def add_habit(
        self,
        name: str,
        icon: str,
        owner_id: int | None,
        schedule: Schedule,
        goal: Goal,
        time_of_day: TimeOfDay = TimeOfDay.ANY,
        cue: str = "",
        small_step: str = "",
    ) -> Habit:
        rule = Rule(self._board.today(), self._in_household_weeks(schedule), goal)
        habit = self._store.add_habit(
            name,
            owner_id,
            rule,
            icon=icon,
            sort_order=self._last_place(),
            time_of_day=time_of_day,
            cue=cue,
            small_step=small_step,
        )
        self._board.changed()
        return habit

    def update_habit(
        self,
        habit_id: int,
        name: str,
        icon: str,
        schedule: Schedule,
        goal: Goal,
        time_of_day: TimeOfDay = TimeOfDay.ANY,
        cue: str = "",
        small_step: str = "",
    ) -> Habit:
        """Change a habit. A new schedule or goal applies from today."""
        habit = self._store.habit(habit_id)
        latest = habit.rules[-1]
        old = latest.schedule
        if isinstance(schedule, TimesPerWeek) and isinstance(old, TimesPerWeek):
            schedule = replace(schedule, week_start=old.week_start)
        else:
            schedule = self._in_household_weeks(schedule)
        if (schedule, goal) != (latest.schedule, latest.goal):
            habit = self._store.change_rule(habit_id, self._board.today(), schedule, goal)
        if time_of_day is not habit.time_of_day:
            habit = replace(habit, time_of_day=time_of_day, sort_order=self._last_place())
        habit = replace(habit, name=name, icon=icon, cue=cue, small_step=small_step)
        self._store.update_habit(habit)
        self._board.changed()
        return habit

    def archive_habit(self, habit_id: int) -> Habit:
        """Take a habit off the board, keeping its history."""
        habit = self._store.habit(habit_id)
        if habit.archived_on is None:
            habit = replace(habit, archived_on=self._board.today())
            self._store.update_habit(habit)
            self._board.changed()
        return habit

    def restore_habit(self, habit_id: int) -> Habit:
        habit = self._store.restore_habit(habit_id, self._board.today())
        self._board.changed()
        return habit

    def order_habits(self, habit_ids: Sequence[int]) -> None:
        self._store.order_habits(habit_ids)
        self._board.changed()

    def _last_place(self) -> int:
        return max((habit.sort_order for habit in self.habits()), default=-1) + 1

    def _in_household_weeks(self, schedule: Schedule) -> Schedule:
        if isinstance(schedule, TimesPerWeek):
            return replace(schedule, week_start=self._board.household().week_start)
        return schedule
