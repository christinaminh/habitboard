"""Reads and writes the household's data."""

import json
import sqlite3
import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from habitboard.core.days import ONE_DAY
from habitboard.core.habits import (
    Checkbox,
    Completion,
    Goal,
    Habit,
    Paused,
    Rule,
    Schedule,
    TimeOfDay,
)
from habitboard.core.household import Avatar, AvatarKind, Household, Person
from habitboard.core.reasons import Topic
from habitboard.core.screens import Night, NightMode, Screen, make_slug
from habitboard.core.subtasks import arrange
from habitboard.storage.codec import (
    goal_from_json,
    goal_to_json,
    moment_from_text,
    moment_to_text,
    schedule_from_json,
    schedule_to_json,
)
from habitboard.storage.database import Database
from habitboard.storage.transfer import Export, export_household, import_household


class NotFoundError(LookupError):
    """The person, habit or completion does not exist."""


class NotAllowedError(ValueError):
    """The change does not make sense, such as completing an archived habit."""


MAX_SCREENS = 50


class Store:
    def __init__(self, database: Database) -> None:
        self._db = database

    # Export and import

    def export(self, app_version: str, now: datetime) -> Export:
        return export_household(self._db, app_version, now)

    def replace_with(self, data: Export, now: datetime) -> str:
        """Replace the household with an export. Returns the name of a copy made first."""
        copy = self._db.path.with_name(f"{self._db.path.name}.before-import-{now:%Y%m%d-%H%M%S}")
        self._db.copy_to(copy)
        import_household(self._db, data)
        return copy.name

    # Household

    def household(self) -> Household | None:
        """Return the household, or None before first-run setup."""
        with self._db.read() as db:
            row = db.execute("SELECT * FROM household").fetchone()
        if row is None:
            return None
        return Household(
            row["name"],
            ZoneInfo(row["time_zone"]),
            time.fromisoformat(row["day_reset"]),
            row["locale"],
            row["week_start"],
        )

    def save_household(self, household: Household) -> None:
        with self._db.write() as db:
            _save_household(db, household)

    def set_up(self, household: Household, password_hash: str, people: Iterable[Person]) -> None:
        """Save a new household, all or nothing. The IDs of the people are ignored."""
        with self._db.write() as db:
            if db.execute("SELECT 1 FROM household").fetchone():
                raise NotAllowedError("the household is already set up")
            _save_household(db, household)
            _save_password(db, password_hash)
            for order, person in enumerate(people):
                _add_person(db, replace(person, sort_order=order))

    # Admin login

    def password_hash(self) -> str | None:
        with self._db.read() as db:
            row = db.execute("SELECT password_hash FROM admin").fetchone()
        return row["password_hash"] if row else None

    def save_password_hash(self, password_hash: str) -> None:
        """Change the password and log everyone out."""
        with self._db.write() as db:
            _save_password(db, password_hash)
            db.execute("DELETE FROM sessions")

    def add_session(self, token_hash: str, now: datetime, expires_at: datetime) -> None:
        with self._db.write() as db:
            db.execute("DELETE FROM sessions WHERE expires_at <= ?", (moment_to_text(now),))
            db.execute(
                "INSERT INTO sessions (token_hash, expires_at) VALUES (?, ?)",
                (token_hash, moment_to_text(expires_at)),
            )

    def has_session(self, token_hash: str, now: datetime) -> bool:
        with self._db.read() as db:
            row = db.execute(
                "SELECT 1 FROM sessions WHERE token_hash = ? AND expires_at > ?",
                (token_hash, moment_to_text(now)),
            ).fetchone()
        return row is not None

    def remove_session(self, token_hash: str) -> None:
        with self._db.write() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    # People

    def people(self, *, include_archived: bool = False) -> list[Person]:
        with self._db.read() as db:
            rows = db.execute(
                "SELECT * FROM people WHERE ? OR archived_at IS NULL ORDER BY sort_order, id",
                (include_archived,),
            ).fetchall()
        return [_person(row) for row in rows]

    def add_person(
        self,
        name: str,
        color: str,
        avatar: Avatar | None = None,
        sort_order: int = 0,
        joined_on: date | None = None,
    ) -> Person:
        person = Person(0, name, color, avatar or Avatar(), sort_order, joined_on=joined_on)
        with self._db.write() as db:
            return _add_person(db, person)

    def person(self, person_id: int) -> Person:
        with self._db.read() as db:
            return _load_person(db, person_id)

    def update_person(self, person: Person) -> None:
        """Save a person's name, color, avatar and place."""
        with self._db.write() as db:
            if (
                person.avatar.kind is AvatarKind.IMAGE
                and not db.execute(
                    "SELECT 1 FROM images WHERE id = ?", (person.avatar.value,)
                ).fetchone()
            ):
                raise NotFoundError(f"image {person.avatar.value}")
            cursor = db.execute(
                "UPDATE people SET name = ?, color = ?, avatar = ?, sort_order = ? WHERE id = ?",
                (
                    person.name,
                    person.color,
                    _avatar_json(person.avatar),
                    person.sort_order,
                    person.id,
                ),
            )
            if cursor.rowcount == 0:
                raise NotFoundError(f"person {person.id}")
            db.execute("DELETE FROM images WHERE id NOT IN (SELECT avatar ->> 'value' FROM people)")

    def archive_person(self, person_id: int, at: datetime) -> None:
        """Take a person off the board, keeping their history. Someone must remain."""
        with self._db.write() as db:
            if _load_person(db, person_id).archived_at:
                return
            [others] = db.execute(
                "SELECT COUNT(*) FROM people WHERE archived_at IS NULL AND id != ?", (person_id,)
            ).fetchone()
            if not others:
                raise NotAllowedError("the household needs at least one person")
            db.execute(
                "UPDATE people SET archived_at = ? WHERE id = ?", (moment_to_text(at), person_id)
            )
            db.execute(
                "UPDATE screens SET default_person_id = NULL WHERE default_person_id = ?",
                (person_id,),
            )

    def restore_person(self, person_id: int, last_day: date, today: date) -> None:
        """Bring a person back, without counting the days after `last_day` as missed."""
        with self._db.write() as db:
            if _load_person(db, person_id).archived_at is None:
                return
            db.execute("UPDATE people SET archived_at = NULL WHERE id = ?", (person_id,))
            if last_day + ONE_DAY >= today:
                return
            # Shared habits have one set of rules for everyone, so for those the person starts anew.
            db.execute(
                "UPDATE people SET joined_on = ? WHERE id = ?", (today.isoformat(), person_id)
            )
            rows = db.execute(
                "SELECT id FROM habits WHERE owner_id = ? AND archived_on IS NULL", (person_id,)
            ).fetchall()
            for row in rows:
                habit = _load_habit(db, row["id"])
                if habit.rules[-1].effective_from <= last_day:
                    _pause(db, habit, last_day, today)

    def order_people(self, person_ids: Iterable[int]) -> None:
        self._order("people", person_ids)

    # Pictures

    def add_image(self, image_id: str, png: bytes) -> None:
        with self._db.write() as db:
            db.execute("INSERT OR IGNORE INTO images (id, png) VALUES (?, ?)", (image_id, png))

    def image(self, image_id: str) -> bytes:
        with self._db.read() as db:
            row = db.execute("SELECT png FROM images WHERE id = ?", (image_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"image {image_id}")
        png: bytes = row["png"]
        return png

    # Screens

    def screens(self) -> list[Screen]:
        with self._db.read() as db:
            rows = db.execute("SELECT * FROM screens ORDER BY name, id").fetchall()
        return [_screen(row) for row in rows]

    def add_screen(
        self, name: str, default_person_id: int | None = None, idle_seconds: int = 60
    ) -> Screen:
        with self._db.write() as db:
            if default_person_id is not None:
                _load_person(db, default_person_id)
            taken = [row["slug"] for row in db.execute("SELECT slug FROM screens")]
            if len(taken) >= MAX_SCREENS:
                raise NotAllowedError(f"there are already {MAX_SCREENS} screens")
            slug = make_slug(name, taken)
            cursor = db.execute(
                "INSERT INTO screens (slug, name, default_person_id, idle_seconds) "
                "VALUES (?, ?, ?, ?)",
                (slug, name, default_person_id, idle_seconds),
            )
        return Screen(_new_id(cursor), slug, name, default_person_id, idle_seconds)

    def update_screen(
        self,
        screen_id: int,
        name: str,
        default_person_id: int | None,
        idle_seconds: int,
        night: Night,
    ) -> None:
        """Change a screen. Its address stays the same, so the device keeps working."""
        with self._db.write() as db:
            if default_person_id is not None:
                _load_person(db, default_person_id)
            cursor = db.execute(
                "UPDATE screens SET name = ?, default_person_id = ?, idle_seconds = ?, "
                "night_mode = ?, night_starts_at = ?, night_ends_at = ? WHERE id = ?",
                (
                    name,
                    default_person_id,
                    idle_seconds,
                    night.mode,
                    night.starts_at.isoformat("minutes"),
                    night.ends_at.isoformat("minutes"),
                    screen_id,
                ),
            )
            if cursor.rowcount == 0:
                raise NotFoundError(f"screen {screen_id}")

    def remove_screen(self, screen_id: int) -> None:
        with self._db.write() as db:
            if db.execute("DELETE FROM screens WHERE id = ?", (screen_id,)).rowcount == 0:
                raise NotFoundError(f"screen {screen_id}")

    # Habits

    def habits(self, *, include_archived: bool = False) -> list[Habit]:
        """Return habits in the order the household chose, with subtasks after their parent."""
        with self._db.read() as db:
            rows = db.execute(
                "SELECT * FROM habits WHERE ? OR archived_on IS NULL",
                (include_archived,),
            ).fetchall()
            rules: dict[int, list[Rule]] = {}
            for row in db.execute("SELECT * FROM habit_rules ORDER BY habit_id, effective_from"):
                rules.setdefault(row["habit_id"], []).append(_rule(row))
        habits = [_habit(row, rules[row["id"]]) for row in rows]
        return arrange(habits)

    def habit(self, habit_id: int) -> Habit:
        with self._db.read() as db:
            return _load_habit(db, habit_id)

    def add_habit(
        self,
        name: str,
        owner_id: int | None,
        rule: Rule,
        *,
        icon: str = "",
        sort_order: int = 0,
        time_of_day: TimeOfDay = TimeOfDay.ANY,
        cue: str = "",
        small_step: str = "",
        topic: Topic | None = None,
        parent_id: int | None = None,
    ) -> Habit:
        with self._db.write() as db:
            if owner_id is not None:
                _load_person(db, owner_id)
            cursor = db.execute(
                "INSERT INTO habits (owner_id, name, icon, sort_order, time_of_day, cue, "
                "small_step, topic, parent_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (owner_id, name, icon, sort_order, time_of_day, cue, small_step, topic, parent_id),
            )
            habit_id = _new_id(cursor)
            _save_rule(db, habit_id, rule)
        return Habit(
            habit_id,
            name,
            owner_id,
            (rule,),
            icon,
            sort_order,
            time_of_day=time_of_day,
            cue=cue,
            small_step=small_step,
            topic=topic,
            parent_id=parent_id,
        )

    def update_habit(self, habit: Habit) -> None:
        """Save the habit's name, icon, place in the day and archive date.

        The owner is fixed, because past completions belong to them. Use `change_rule` for the
        schedule and goal.
        """
        with self._db.write() as db:
            cursor = db.execute(
                "UPDATE habits SET name = ?, icon = ?, sort_order = ?, archived_on = ?, "
                "time_of_day = ?, cue = ?, small_step = ?, topic = ?, parent_id = ? WHERE id = ?",
                (
                    habit.name,
                    habit.icon,
                    habit.sort_order,
                    habit.archived_on.isoformat() if habit.archived_on else None,
                    habit.time_of_day,
                    habit.cue,
                    habit.small_step,
                    habit.topic,
                    habit.parent_id,
                    habit.id,
                ),
            )
            if cursor.rowcount == 0:
                raise NotFoundError(f"habit {habit.id}")

    def change_rule(self, habit_id: int, today: date, schedule: Schedule, goal: Goal) -> Habit:
        """Change the schedule or goal from today on, leaving earlier days as they were."""
        with self._db.write() as db:
            habit = _load_habit(db, habit_id)
            if habit.archived_on:
                raise NotAllowedError("the habit is archived")
            if habit.rules[-1].effective_from > today:
                raise NotAllowedError("the habit has a later rule")
            _save_rule(db, habit_id, Rule(today, schedule, goal))
            return _load_habit(db, habit_id)

    def restore_habit(self, habit_id: int, today: date) -> Habit:
        """Bring back an archived habit, pausing it for the days in between."""
        with self._db.write() as db:
            habit = _load_habit(db, habit_id)
            if habit.archived_on is None:
                return habit
            db.execute("UPDATE habits SET archived_on = NULL WHERE id = ?", (habit_id,))
            _pause(db, habit, habit.archived_on, today)
            return _load_habit(db, habit_id)

    def order_habits(self, habit_ids: Iterable[int]) -> None:
        """Save the order of habits. Any left out keep their place number."""
        self._order("habits", habit_ids)

    def _order(self, table: str, ids: Iterable[int]) -> None:
        with self._db.write() as db:
            db.executemany(
                f"UPDATE {table} SET sort_order = ? WHERE id = ?",
                [(order, item) for order, item in enumerate(ids)],
            )

    # Reasons

    def reasons(self) -> dict[tuple[int, int], str]:
        """Return why each habit matters to someone, by habit and person."""
        with self._db.read() as db:
            rows = db.execute("SELECT habit_id, person_id, why FROM habit_reasons").fetchall()
        return {(row["habit_id"], row["person_id"]): row["why"] for row in rows}

    def set_reason(self, habit_id: int, person_id: int, why: str) -> None:
        with self._db.write() as db:
            if _load_habit(db, habit_id).owner_id not in (None, _load_person(db, person_id).id):
                raise NotAllowedError("the habit belongs to someone else")
            db.execute(
                "DELETE FROM habit_reasons WHERE habit_id = ? AND person_id = ?",
                (habit_id, person_id),
            )
            if why:
                db.execute(
                    "INSERT INTO habit_reasons (habit_id, person_id, why) VALUES (?, ?, ?)",
                    (habit_id, person_id, why),
                )

    # Suggestions

    def dismissed_suggestions(self, since: date) -> set[str]:
        with self._db.read() as db:
            rows = db.execute(
                "SELECT suggestion FROM dismissed_suggestions WHERE dismissed_on > ?",
                (since.isoformat(),),
            ).fetchall()
        return {row["suggestion"] for row in rows}

    def dismiss_suggestion(self, suggestion: str, day: date) -> None:
        with self._db.write() as db:
            db.execute(
                "INSERT OR REPLACE INTO dismissed_suggestions (suggestion, dismissed_on) "
                "VALUES (?, ?)",
                (suggestion, day.isoformat()),
            )

    # Completions

    def record(self, completion: Completion) -> Completion:
        """Save a completion and return the one that counts.

        Sending the same ID again returns the first one, even if it was cancelled since. A checkbox
        the person has already done returns the existing completion, so tapping it on two screens
        at the same moment still needs only one undo.
        """
        return self.record_all([completion])[0]

    def record_all(self, completions: Iterable[Completion]) -> list[Completion]:
        """Save many completions together, or none if one is not allowed."""
        with self._db.write() as db:
            return [_record(db, completion) for completion in completions]

    def set_amount(
        self, habit_id: int, person_id: int, day: date, amount: int, at: datetime
    ) -> None:
        """Make a day's total exactly `amount`, undoing the latest taps first if it is lower."""
        with self._db.write() as db:
            rows = db.execute(
                "SELECT id, amount FROM completions WHERE habit_id = ? AND person_id = ? "
                "AND habit_day = ? AND cancelled_at IS NULL ORDER BY completed_at DESC, id DESC",
                (habit_id, person_id, day.isoformat()),
            ).fetchall()
            total = sum(row["amount"] for row in rows)
            for row in rows:
                if total <= amount:
                    break
                db.execute(
                    "UPDATE completions SET cancelled_at = ? WHERE id = ?",
                    (moment_to_text(at), row["id"]),
                )
                total -= row["amount"]
            if total < amount:
                new_id = uuid.uuid4().hex
                _record(db, Completion(new_id, habit_id, person_id, day, at, amount - total))

    def has_completion(self, completion_id: str) -> bool:
        with self._db.read() as db:
            row = db.execute("SELECT 1 FROM completions WHERE id = ?", (completion_id,)).fetchone()
        return row is not None

    def completion(self, completion_id: str) -> Completion:
        with self._db.read() as db:
            row = db.execute("SELECT * FROM completions WHERE id = ?", (completion_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"completion {completion_id}")
        return _completion(row)

    def cancel(self, completion_id: str, at: datetime) -> Completion:
        """Undo a completion. Undoing it again changes nothing."""
        return self.cancel_all([completion_id], at)[0]

    def cancel_all(self, completion_ids: Iterable[str], at: datetime) -> list[Completion]:
        """Undo completions together."""
        with self._db.write() as db:
            return [_cancel(db, completion_id, at) for completion_id in completion_ids]

    def daily_totals(self) -> dict[tuple[int, int], Counter[date]]:
        """Return the total for each day, by habit and person."""
        totals: dict[tuple[int, int], Counter[date]] = {}
        with self._db.read() as db:
            for habit_id, person_id, day, amount in db.execute(
                "SELECT habit_id, person_id, habit_day, SUM(amount) FROM completions "
                "WHERE cancelled_at IS NULL GROUP BY habit_id, person_id, habit_day"
            ):
                days = totals.setdefault((habit_id, person_id), Counter())
                days[date.fromisoformat(day)] = amount
        return totals

    def completions(
        self, *, first: date = date.min, last: date = date.max, habit_id: int | None = None
    ) -> list[Completion]:
        """Return the completions that count, oldest first."""
        with self._db.read() as db:
            rows = db.execute(
                "SELECT * FROM completions WHERE cancelled_at IS NULL "
                "AND habit_day BETWEEN ? AND ? AND (? IS NULL OR habit_id = ?) "
                "ORDER BY habit_day, completed_at, id",
                (first.isoformat(), last.isoformat(), habit_id, habit_id),
            ).fetchall()
        return [_completion(row) for row in rows]


def _cancel(db: sqlite3.Connection, completion_id: str, at: datetime) -> Completion:
    db.execute(
        "UPDATE completions SET cancelled_at = ? WHERE id = ? AND cancelled_at IS NULL",
        (moment_to_text(at), completion_id),
    )
    row = db.execute("SELECT * FROM completions WHERE id = ?", (completion_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"completion {completion_id}")
    return _completion(row)


def _record(db: sqlite3.Connection, completion: Completion) -> Completion:
    row = db.execute("SELECT * FROM completions WHERE id = ?", (completion.id,)).fetchone()
    if row:
        return _completion(row)
    habit = _load_habit(db, completion.habit_id)
    person = _load_person(db, completion.person_id)
    if person.archived_at:
        raise NotAllowedError("the person is archived")
    if habit.owner_id not in (None, person.id):
        raise NotAllowedError("a personal habit can only be completed for its owner")
    own = habit.for_person(person)
    rule = own.rule_on(completion.habit_day) if own else None
    if rule is None:
        raise NotAllowedError("the habit is not active on that day")
    if isinstance(rule.goal, Checkbox):
        completion = replace(completion, amount=1)
        row = db.execute(
            "SELECT * FROM completions "
            "WHERE habit_id = ? AND person_id = ? AND habit_day = ? AND cancelled_at IS NULL",
            (completion.habit_id, completion.person_id, completion.habit_day.isoformat()),
        ).fetchone()
        if row:
            return _completion(row)
    db.execute(
        "INSERT INTO completions "
        "(id, habit_id, person_id, habit_day, completed_at, amount) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            completion.id,
            completion.habit_id,
            completion.person_id,
            completion.habit_day.isoformat(),
            moment_to_text(completion.completed_at),
            completion.amount,
        ),
    )
    return completion


def _new_id(cursor: sqlite3.Cursor) -> int:
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def _load_person(db: sqlite3.Connection, person_id: int) -> Person:
    row = db.execute("SELECT * FROM people WHERE id = ?", (person_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"person {person_id}")
    return _person(row)


def _load_habit(db: sqlite3.Connection, habit_id: int) -> Habit:
    row = db.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"habit {habit_id}")
    rules = db.execute(
        "SELECT * FROM habit_rules WHERE habit_id = ? ORDER BY effective_from", (habit_id,)
    )
    return _habit(row, [_rule(rule) for rule in rules])


def _save_rule(db: sqlite3.Connection, habit_id: int, rule: Rule) -> None:
    db.execute(
        "INSERT OR REPLACE INTO habit_rules (habit_id, effective_from, schedule, goal) "
        "VALUES (?, ?, ?, ?)",
        (
            habit_id,
            rule.effective_from.isoformat(),
            schedule_to_json(rule.schedule),
            goal_to_json(rule.goal),
        ),
    )


def _pause(db: sqlite3.Connection, habit: Habit, last_day: date, today: date) -> None:
    """Pause a habit after its last day, and resume it today with the same schedule and goal."""
    first = last_day + ONE_DAY
    if first < today:
        latest = habit.rules[-1]
        _save_rule(db, habit.id, Rule(first, Paused(), latest.goal))
        _save_rule(db, habit.id, Rule(today, latest.schedule, latest.goal))


def _save_household(db: sqlite3.Connection, household: Household) -> None:
    db.execute(
        "INSERT OR REPLACE INTO household "
        "(id, name, time_zone, day_reset, locale, week_start) VALUES (1, ?, ?, ?, ?, ?)",
        (
            household.name,
            household.time_zone.key,
            household.day_reset.isoformat("minutes"),
            household.locale,
            household.week_start,
        ),
    )


def _save_password(db: sqlite3.Connection, password_hash: str) -> None:
    db.execute("INSERT OR REPLACE INTO admin (id, password_hash) VALUES (1, ?)", (password_hash,))


def _add_person(db: sqlite3.Connection, person: Person) -> Person:
    cursor = db.execute(
        "INSERT INTO people (name, color, avatar, sort_order, joined_on) VALUES (?, ?, ?, ?, ?)",
        (
            person.name,
            person.color,
            _avatar_json(person.avatar),
            person.sort_order,
            person.joined_on.isoformat() if person.joined_on else None,
        ),
    )
    return replace(person, id=_new_id(cursor))


def _avatar_json(avatar: Avatar) -> str:
    return json.dumps({"kind": avatar.kind, "value": avatar.value})


def _person(row: sqlite3.Row) -> Person:
    avatar = json.loads(row["avatar"])
    return Person(
        row["id"],
        row["name"],
        row["color"],
        Avatar(AvatarKind(avatar["kind"]), avatar["value"]),
        row["sort_order"],
        moment_from_text(row["archived_at"]) if row["archived_at"] else None,
        date.fromisoformat(row["joined_on"]) if row["joined_on"] else None,
    )


def _screen(row: sqlite3.Row) -> Screen:
    return Screen(
        row["id"],
        row["slug"],
        row["name"],
        row["default_person_id"],
        row["idle_seconds"],
        Night(
            NightMode(row["night_mode"]),
            time.fromisoformat(row["night_starts_at"]),
            time.fromisoformat(row["night_ends_at"]),
        ),
    )


def _rule(row: sqlite3.Row) -> Rule:
    return Rule(
        date.fromisoformat(row["effective_from"]),
        schedule_from_json(row["schedule"]),
        goal_from_json(row["goal"]),
    )


def _habit(row: sqlite3.Row, rules: list[Rule]) -> Habit:
    return Habit(
        row["id"],
        row["name"],
        row["owner_id"],
        tuple(rules),
        row["icon"],
        row["sort_order"],
        date.fromisoformat(row["archived_on"]) if row["archived_on"] else None,
        TimeOfDay(row["time_of_day"]),
        row["cue"],
        row["small_step"],
        Topic(row["topic"]) if row["topic"] else None,
        row["parent_id"],
    )


def _completion(row: sqlite3.Row) -> Completion:
    return Completion(
        row["id"],
        row["habit_id"],
        row["person_id"],
        date.fromisoformat(row["habit_day"]),
        moment_from_text(row["completed_at"]),
        row["amount"],
        moment_from_text(row["cancelled_at"]) if row["cancelled_at"] else None,
    )
