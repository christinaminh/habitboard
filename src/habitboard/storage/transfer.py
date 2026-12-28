"""The versioned export of a whole household. The format is described in docs/export-format.md."""

import base64
import binascii
import json
import sqlite3
from datetime import UTC, date, datetime, time
from typing import Annotated, Any, Literal, Self
from zoneinfo import ZoneInfo, available_timezones

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from habitboard.core.household import AvatarKind
from habitboard.core.reasons import Topic
from habitboard.core.screens import NightMode
from habitboard.images import BadImageError, clean_png
from habitboard.storage.codec import moment_to_text
from habitboard.storage.database import Database

FORMAT = "habitboard"
VERSION = 1


class BadExportError(ValueError):
    """The file is not an export this version can read."""


def _time_zone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("unknown time zone")
    ZoneInfo(value)
    return value


def _image(value: str) -> str:
    try:
        png = clean_png(base64.b64decode(value, validate=True))
    except (binascii.Error, BadImageError) as error:
        raise ValueError(f"not a small PNG: {error}") from error
    return base64.b64encode(png).decode()


Id = Annotated[int, Field(ge=1, le=2**53)]
Name = Annotated[str, Field(min_length=1, max_length=40)]
ImageId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
WeekStart = Annotated[int, Field(ge=0, le=6)]


class Item(BaseModel):
    # Unknown fields are refused, because dropping them silently would lose data.
    model_config = ConfigDict(extra="forbid")


class HouseholdItem(Item):
    name: Name
    time_zone: Annotated[str, AfterValidator(_time_zone)]
    day_reset: time
    locale: str = Field(max_length=35)
    week_start: WeekStart


class AvatarItem(Item):
    kind: AvatarKind
    value: str = Field(max_length=64)


class PersonItem(Item):
    id: Id
    name: Name
    color: str = Field(pattern=r"^#[0-9a-f]{6}$")
    avatar: AvatarItem
    joined_on: date | None
    archived_at: AwareDatetime | None


class DailyItem(Item):
    kind: Literal["daily"]


class WeekdaysItem(Item):
    kind: Literal["weekdays"]
    days: list[WeekStart] = Field(min_length=1, max_length=7)


class TimesPerWeekItem(Item):
    kind: Literal["times_per_week"]
    times: int = Field(ge=1, le=7)
    week_start: WeekStart


class PausedItem(Item):
    kind: Literal["paused"]


class CheckboxItem(Item):
    kind: Literal["checkbox"]


class CountItem(Item):
    kind: Literal["count"]
    target: int = Field(ge=1, le=100_000)
    unit: str = Field(max_length=40)


class RuleItem(Item):
    effective_from: date
    schedule: Annotated[
        DailyItem | WeekdaysItem | TimesPerWeekItem | PausedItem, Field(discriminator="kind")
    ]
    goal: Annotated[CheckboxItem | CountItem, Field(discriminator="kind")]


class HabitItem(Item):
    id: Id
    name: Name
    icon: str = Field(max_length=16)
    owner_id: Id | None
    time_of_day: Literal["morning", "afternoon", "evening", "night", "any"]
    cue: str = Field(max_length=40)
    small_step: str = Field(max_length=40)
    topic: Topic | None
    parent_id: Id | None = None
    archived_on: date | None
    rules: list[RuleItem] = Field(min_length=1)


class ReasonItem(Item):
    habit_id: Id
    person_id: Id
    why: str = Field(min_length=1, max_length=80)


class CompletionItem(Item):
    id: str = Field(min_length=1, max_length=100)
    habit_id: Id
    person_id: Id
    day: date
    completed_at: AwareDatetime
    amount: int = Field(ge=1, le=100_000)
    cancelled_at: AwareDatetime | None


class ScreenItem(Item):
    slug: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    name: Name
    default_person_id: Id | None
    idle_seconds: int = Field(ge=1, le=86_400)
    night_mode: NightMode
    night_starts_at: time
    night_ends_at: time


class Export(Item):
    format: Literal["habitboard"] = "habitboard"
    version: Literal[1] = 1
    app_version: str
    exported_at: AwareDatetime
    household: HouseholdItem
    people: list[PersonItem]
    images: dict[ImageId, Annotated[str, AfterValidator(_image)]]
    habits: list[HabitItem]
    reasons: list[ReasonItem]
    completions: list[CompletionItem]
    screens: list[ScreenItem]

    @model_validator(mode="after")
    def _belongs_together(self) -> Self:
        people = {person.id for person in self.people}
        habits = {habit.id for habit in self.habits}
        if all(person.archived_at for person in self.people):
            raise ValueError("at least one person must not be archived")
        for person in self.people:
            if person.avatar.kind is AvatarKind.IMAGE and person.avatar.value not in self.images:
                raise ValueError(f"person {person.id} uses a missing image")
        used = [habit.owner_id for habit in self.habits]
        used += [screen.default_person_id for screen in self.screens]
        used += [item.person_id for item in self.completions]
        used += [item.person_id for item in self.reasons]
        if missing := {item for item in used if item is not None} - people:
            raise ValueError(f"unknown people: {sorted(missing)}")
        used_habits = [item.habit_id for item in self.completions]
        used_habits += [item.habit_id for item in self.reasons]
        if unknown := set(used_habits) - habits:
            raise ValueError(f"unknown habits: {sorted(unknown)}")
        by_id = {habit.id: habit for habit in self.habits}
        for habit in self.habits:
            if habit.parent_id is None:
                continue
            parent = by_id.get(habit.parent_id)
            if parent is None or parent.parent_id or parent.owner_id not in (None, habit.owner_id):
                raise ValueError(f"habit {habit.id} cannot be a subtask of {habit.parent_id}")
        return self


def export_household(database: Database, app_version: str, now: datetime) -> Export:
    """Read everything except the admin password and who is logged in."""
    with database.read() as db:

        def rows(query: str) -> list[dict[str, Any]]:
            return [dict(row) for row in db.execute(query)]

        rules: dict[int, list[dict[str, Any]]] = {}
        for rule in rows("SELECT * FROM habit_rules ORDER BY habit_id, effective_from"):
            rule["schedule"], rule["goal"] = json.loads(rule["schedule"]), json.loads(rule["goal"])
            rules.setdefault(rule.pop("habit_id"), []).append(rule)
        [household] = rows("SELECT name, time_zone, day_reset, locale, week_start FROM household")
        people = rows(
            "SELECT id, name, color, avatar, joined_on, archived_at FROM people "
            "ORDER BY sort_order, id"
        )
        habits = rows(
            "SELECT id, name, icon, owner_id, time_of_day, cue, small_step, topic, parent_id, "
            "archived_on FROM habits ORDER BY sort_order, id"
        )
        return Export.model_validate(
            {
                "app_version": app_version,
                "exported_at": now.astimezone(UTC),
                "household": household,
                "people": [{**item, "avatar": json.loads(item["avatar"])} for item in people],
                "images": {
                    item["id"]: base64.b64encode(item["png"]).decode()
                    for item in rows("SELECT id, png FROM images")
                },
                "habits": [{**item, "rules": rules[item["id"]]} for item in habits],
                "reasons": rows(
                    "SELECT habit_id, person_id, why FROM habit_reasons "
                    "ORDER BY habit_id, person_id"
                ),
                "completions": rows(
                    "SELECT id, habit_id, person_id, habit_day AS day, completed_at, amount, "
                    "cancelled_at FROM completions ORDER BY habit_day, completed_at, id"
                ),
                "screens": rows(
                    "SELECT slug, name, default_person_id, idle_seconds, night_mode, "
                    "night_starts_at, night_ends_at FROM screens ORDER BY id"
                ),
            }
        )


def read_export(data: bytes) -> Export:
    """Check a file completely before anything is changed."""
    try:
        content = json.loads(data)
    except ValueError as error:
        raise BadExportError("the file is not JSON") from error
    if not isinstance(content, dict) or content.get("format") != FORMAT:
        raise BadExportError("the file is not a Habitboard export")
    if content.get("version") != VERSION:
        raise BadExportError(f"this Habitboard reads version {VERSION} of the format")
    try:
        return Export.model_validate(content)
    except ValidationError as error:
        first = error.errors()[0]
        place = ".".join(str(part) for part in first["loc"])
        raise BadExportError(f"{place or 'the file'}: {first['msg']}") from error


def import_household(database: Database, data: Export) -> None:
    """Replace the household with an export, all or nothing. The admin password stays."""
    with database.write() as db:
        for table in (
            "completions", "dismissed_suggestions", "habit_reasons", "habit_rules", "habits",
            "screens", "people", "images", "household",
        ):  # fmt: skip
            db.execute(f"DELETE FROM {table}")
        try:
            _insert(db, data)
        except sqlite3.IntegrityError as error:
            raise BadExportError(f"the file repeats an ID: {error}") from error


def _insert(db: sqlite3.Connection, data: Export) -> None:
    home = data.household
    db.execute(
        "INSERT INTO household (id, name, time_zone, day_reset, locale, week_start) "
        "VALUES (1, ?, ?, ?, ?, ?)",
        (
            home.name,
            home.time_zone,
            home.day_reset.isoformat("minutes"),
            home.locale,
            home.week_start,
        ),
    )
    db.executemany(
        "INSERT INTO images (id, png) VALUES (?, ?)",
        [(key, base64.b64decode(value)) for key, value in data.images.items()],
    )
    db.executemany(
        "INSERT INTO people (id, name, color, avatar, sort_order, joined_on, archived_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (p.id, p.name, p.color, p.avatar.model_dump_json(), order, _day(p.joined_on),
             _moment(p.archived_at))
            for order, p in enumerate(data.people)
        ],
    )  # fmt: skip
    db.executemany(
        "INSERT INTO habits (id, name, icon, owner_id, time_of_day, cue, small_step, topic, "
        "archived_on, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (h.id, h.name, h.icon, h.owner_id, h.time_of_day, h.cue, h.small_step,
             h.topic, _day(h.archived_on), order)
            for order, h in enumerate(data.habits)
        ],
    )  # fmt: skip
    # Afterwards, because a subtask can come before its parent in the file.
    db.executemany(
        "UPDATE habits SET parent_id = ? WHERE id = ?", [(h.parent_id, h.id) for h in data.habits]
    )
    db.executemany(
        "INSERT INTO habit_reasons (habit_id, person_id, why) VALUES (?, ?, ?)",
        [(item.habit_id, item.person_id, item.why) for item in data.reasons],
    )
    db.executemany(
        "INSERT INTO habit_rules (habit_id, effective_from, schedule, goal) VALUES (?, ?, ?, ?)",
        [
            (h.id, _day(rule.effective_from), rule.schedule.model_dump_json(),
             rule.goal.model_dump_json())
            for h in data.habits
            for rule in h.rules
        ],
    )  # fmt: skip
    db.executemany(
        "INSERT INTO completions (id, habit_id, person_id, habit_day, completed_at, amount, "
        "cancelled_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (c.id, c.habit_id, c.person_id, _day(c.day), _moment(c.completed_at), c.amount,
             _moment(c.cancelled_at))
            for c in data.completions
        ],
    )  # fmt: skip
    db.executemany(
        "INSERT INTO screens (slug, name, default_person_id, idle_seconds, night_mode, "
        "night_starts_at, night_ends_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (s.slug, s.name, s.default_person_id, s.idle_seconds, s.night_mode,
             s.night_starts_at.isoformat("minutes"), s.night_ends_at.isoformat("minutes"))
            for s in data.screens
        ],
    )  # fmt: skip


def _day(day: date | None) -> str | None:
    return day.isoformat() if day else None


def _moment(moment: datetime | None) -> str | None:
    return moment_to_text(moment) if moment else None
