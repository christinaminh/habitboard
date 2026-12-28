"""Changes that need the admin password. Every one reaches the screens through the board."""

import hashlib
from collections.abc import Sequence
from dataclasses import replace
from importlib.metadata import version

from habitboard.auth import hash_password
from habitboard.core.habits import Count, Goal, Habit, Rule, Schedule, TimeOfDay, TimesPerWeek
from habitboard.core.household import Avatar, Household, Person
from habitboard.core.reasons import Topic
from habitboard.core.screens import Night
from habitboard.demo import load_demo
from habitboard.images import clean_png
from habitboard.service import BoardService
from habitboard.storage.store import NotAllowedError, Store
from habitboard.storage.transfer import Export, read_export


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

    def save_household(self, household: Household) -> None:
        self._store.save_household(household)
        self._board.changed()

    # Export and import

    def export(self) -> Export:
        return self._store.export(version("habitboard"), self._board.now())

    def replace_with(self, data: bytes) -> tuple[Export, str]:
        """Replace everything with an export, after copying the database."""
        export = read_export(data)
        copy = self._store.replace_with(export, self._board.now())
        self._board.changed()
        return export, copy

    # People

    def people(self) -> list[Person]:
        return self._store.people(include_archived=True)

    def add_person(self, name: str, color: str, avatar: Avatar) -> Person:
        order = max((person.sort_order for person in self.people()), default=-1) + 1
        person = self._store.add_person(name, color, None, order, self._board.today())
        # Saved in two steps because updating also checks the picture.
        return self.update_person(person.id, name, color, avatar)

    def update_person(self, person_id: int, name: str, color: str, avatar: Avatar) -> Person:
        person = replace(self._store.person(person_id), name=name, color=color, avatar=avatar)
        self._store.update_person(person)
        self._board.changed()
        return person

    def archive_person(self, person_id: int) -> Person:
        """Take a person off the board, keeping their habits and history."""
        self._store.archive_person(person_id, self._board.now())
        self._board.changed()
        return self._store.person(person_id)

    def restore_person(self, person_id: int) -> Person:
        person = self._store.person(person_id)
        if person.archived_at:
            last_day = self._board.household().clock.day_of(person.archived_at)
            self._store.restore_person(person_id, last_day, self._board.today())
            self._board.changed()
        return self._store.person(person_id)

    def order_people(self, person_ids: Sequence[int]) -> None:
        self._store.order_people(person_ids)
        self._board.changed()

    def add_image(self, data: bytes) -> str:
        """Save a picture and return its ID. It is removed again if no person uses it."""
        png = clean_png(data)
        image_id = hashlib.sha256(png).hexdigest()[:32]
        self._store.add_image(image_id, png)
        return image_id

    # Screens

    def update_screen(
        self,
        screen_id: int,
        name: str,
        default_person_id: int | None,
        idle_seconds: int,
        night: Night | None,
    ) -> None:
        """Change a screen. Without a night, it keeps the one it has."""
        if night is None:
            screens = self._store.screens()
            night = next((item.night for item in screens if item.id == screen_id), Night())
        self._store.update_screen(screen_id, name, default_person_id, idle_seconds, night)
        self._board.changed()

    def remove_screen(self, screen_id: int) -> None:
        self._store.remove_screen(screen_id)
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
        topic: Topic | None = None,
        parent_id: int | None = None,
    ) -> Habit:
        rule = Rule(self._board.today(), self._in_household_weeks(schedule), goal)
        self._board.check_parent(Habit(0, name, owner_id, (rule,)), parent_id)
        habit = self._store.add_habit(
            name,
            owner_id,
            rule,
            icon=icon,
            sort_order=self._last_place(),
            time_of_day=time_of_day,
            cue=cue,
            small_step=small_step,
            topic=topic,
            parent_id=parent_id,
        )
        self._board.match_parents()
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
        topic: Topic | None = None,
        parent_id: int | None = None,
    ) -> Habit:
        """Change a habit. A new schedule or goal applies from today."""
        habit = self._store.habit(habit_id)
        if parent_id != habit.parent_id:
            self._board.check_parent(habit, parent_id)
        if isinstance(goal, Count) and any(h.parent_id == habit_id for h in self._store.habits()):
            raise NotAllowedError("a habit with subtasks cannot count")
        latest = habit.rules[-1]
        old = latest.schedule
        if isinstance(schedule, TimesPerWeek) and isinstance(old, TimesPerWeek):
            schedule = replace(schedule, week_start=old.week_start)
        else:
            schedule = self._in_household_weeks(schedule)
        if (schedule, goal) != (latest.schedule, latest.goal):
            habit = self._store.change_rule(habit_id, self._board.today(), schedule, goal)
        place = habit.sort_order if parent_id == habit.parent_id else self._last_place()
        habit = replace(
            habit,
            name=name,
            sort_order=place,
            icon=icon,
            time_of_day=time_of_day,
            cue=cue,
            small_step=small_step,
            topic=topic,
            parent_id=parent_id,
        )
        self._store.update_habit(habit)
        self._board.match_parents()
        self._board.changed()
        return habit

    def archive_habit(self, habit_id: int) -> Habit:
        """Take a habit off the board, keeping its history. Its subtasks stay on the board."""
        habit = self._store.habit(habit_id)
        if habit.archived_on is None:
            habit = replace(habit, archived_on=self._board.today())
            self._store.update_habit(habit)
            for part in self._store.habits():
                if part.parent_id == habit_id:
                    self._store.update_habit(replace(part, parent_id=None))
            self._board.match_parents()
            self._board.changed()
        return habit

    def restore_habit(self, habit_id: int) -> Habit:
        habit = self._store.restore_habit(habit_id, self._board.today())
        if habit.parent_id is not None:
            try:
                self._board.check_parent(habit, habit.parent_id)
            except NotAllowedError:
                habit = replace(habit, parent_id=None)
                self._store.update_habit(habit)
            self._board.match_parents()
        self._board.changed()
        return habit

    def _last_place(self) -> int:
        return max((habit.sort_order for habit in self.habits()), default=-1) + 1

    def _in_household_weeks(self, schedule: Schedule) -> Schedule:
        if isinstance(schedule, TimesPerWeek):
            return replace(schedule, week_start=self._board.household().week_start)
        return schedule
