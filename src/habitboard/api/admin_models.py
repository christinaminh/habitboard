"""The JSON shapes of the admin API."""

from datetime import date, datetime, time
from typing import Annotated, Self
from zoneinfo import ZoneInfo, available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from habitboard.api.models import (
    AvatarOut,
    GoalModel,
    NightModel,
    ScheduleModel,
    StudyOut,
    goal_out,
    schedule_out,
)
from habitboard.auth import MIN_PASSWORD_LENGTH
from habitboard.backup import Backups
from habitboard.core.habits import (
    Checkbox,
    Count,
    Daily,
    Goal,
    Habit,
    Schedule,
    TimeOfDay,
    TimesPerWeek,
    Weekdays,
)
from habitboard.core.household import Avatar, AvatarKind, Household, Person
from habitboard.core.reasons import Topic


def _time_zone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("choose a time zone such as Europe/Berlin")
    return value


Password = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)]
Name = Annotated[str, Field(min_length=1, max_length=40)]


class In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class PasswordIn(BaseModel):
    # Spaces may be part of a password, so they are kept.
    password: str = Field(max_length=200)


class PasswordChangeIn(BaseModel):
    current: str = Field(max_length=200)
    new: Password


class SessionOut(BaseModel):
    needs_setup: bool
    logged_in: bool
    csrf_token: str | None = Field(description="Send as Habitboard-CSRF with every admin change")
    address: str = Field(description="Where other devices on the network can find this page")


class HouseholdSettings(In):
    name: Name
    time_zone: Annotated[str, AfterValidator(_time_zone)]
    day_reset: time = Field(default=time(3), description="When a new day starts, such as 03:00")
    locale: str = Field(default="en-US", pattern=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
    week_start: int = Field(default=6, ge=0, le=6, description="Where Monday is 0")

    def to_domain(self) -> Household:
        reset = self.day_reset.replace(second=0, microsecond=0, tzinfo=None)
        return Household(self.name, ZoneInfo(self.time_zone), reset, self.locale, self.week_start)

    @classmethod
    def of(cls, item: Household) -> "HouseholdSettings":
        return cls(
            name=item.name,
            time_zone=item.time_zone.key,
            day_reset=item.day_reset,
            locale=item.locale,
            week_start=item.week_start,
        )


class AvatarIn(In):
    kind: AvatarKind = AvatarKind.INITIAL
    value: str = Field(default="", max_length=64, description="An emoji, or an uploaded image's ID")

    @model_validator(mode="after")
    def _needs_a_value(self) -> Self:
        if self.kind is AvatarKind.INITIAL:
            self.value = ""
        elif not self.value:
            raise ValueError("an emoji or image avatar needs a value")
        return self

    def to_domain(self) -> Avatar:
        return Avatar(self.kind, self.value)


class PersonIn(In):
    name: Name
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    avatar: AvatarIn = AvatarIn()

    def to_domain(self, person_id: int = 0) -> Person:
        return Person(person_id, self.name, self.color.lower(), self.avatar.to_domain())


class AdminPersonOut(BaseModel):
    id: int
    name: str
    color: str
    avatar: AvatarOut
    archived: bool

    @classmethod
    def of(cls, item: Person) -> "AdminPersonOut":
        return cls(
            id=item.id,
            name=item.name,
            color=item.color,
            avatar=AvatarOut(kind=item.avatar.kind, value=item.avatar.value),
            archived=item.archived_at is not None,
        )


class ImageOut(BaseModel):
    id: str = Field(description="Use as the value of an image avatar. Shown at /avatars/{id}.png")


class ImportOut(BaseModel):
    people: int
    habits: int
    completions: int
    copy_name: str = Field(description="A copy of the old database, next to the live one")


class ScreenEdit(In):
    name: Name
    default_person_id: int | None = Field(description="Null to show everyone")
    idle_seconds: int = Field(ge=10, le=3600, description="When to return to the default view")
    night: NightModel | None = Field(default=None, description="Left out to keep it")


class SetupIn(In):
    household: HouseholdSettings
    password: Password
    people: list[PersonIn] = Field(
        max_length=20, description="Empty to try it with a made-up household"
    )


class HabitEdit(In):
    name: Name
    icon: str = Field(default="", max_length=16)
    time_of_day: TimeOfDay = TimeOfDay.ANY
    cue: str = Field(default="", max_length=40, description="What it follows, in a few words")
    small_step: str = Field(default="", max_length=40, description="Enough on a hard day")
    topic: Topic | None = Field(
        default=None, description="Which study to show after a miss. Null finds it from the name"
    )
    parent_id: int | None = Field(
        default=None, description="The habit this is a subtask of. It must be a checkbox itself"
    )
    schedule: ScheduleModel
    goal: GoalModel

    def schedule_in(self) -> Schedule:
        match self.schedule.kind:
            case "daily":
                return Daily()
            case "weekdays":
                return Weekdays(frozenset(self.schedule.days))
            case "times_per_week":
                return TimesPerWeek(self.schedule.times)

    def goal_in(self) -> Goal:
        match self.goal.kind:
            case "checkbox":
                return Checkbox()
            case "count":
                return Count(self.goal.target, self.goal.unit)


class NameIn(In):
    name: str = Field(max_length=40)


class StudiesOut(BaseModel):
    found: Topic = Field(description="What the name is about")
    studies: list[StudyOut]


class HabitIn(HabitEdit):
    owner_id: int | None = Field(description="Null for a shared habit. This cannot change later")


class AdminHabitOut(BaseModel):
    id: int
    name: str
    icon: str
    owner_id: int | None
    time_of_day: TimeOfDay
    cue: str
    small_step: str
    topic: Topic | None
    parent_id: int | None
    schedule: ScheduleModel
    goal: GoalModel
    started_on: date
    archived_on: date | None

    @classmethod
    def of(cls, item: Habit) -> "AdminHabitOut":
        latest = item.rules[-1]
        return cls(
            id=item.id,
            name=item.name,
            icon=item.icon,
            owner_id=item.owner_id,
            time_of_day=item.time_of_day,
            cue=item.cue,
            small_step=item.small_step,
            topic=item.topic,
            parent_id=item.parent_id,
            schedule=schedule_out(latest.schedule),
            goal=goal_out(latest.goal),
            started_on=item.started_on,
            archived_on=item.archived_on,
        )


class BackupsOut(BaseModel):
    folder: str
    keep: int = Field(description="How many days are kept")
    count: int
    last_at: datetime | None
    copies_elsewhere: bool = Field(description="Whether backup_command is set")
    problem: str | None = Field(description="Why the last backup failed, if it did")

    @classmethod
    def of(cls, backups: Backups) -> "BackupsOut":
        files = backups.files()
        return cls(
            folder=str(backups.folder.absolute()),
            keep=backups.keep,
            count=len(files),
            last_at=files[0].made_at if files else None,
            copies_elsewhere=backups.copies_elsewhere,
            problem=backups.problem,
        )
