"""The JSON shapes of the REST API."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from habitboard.core.habits import Checkbox, Completion, Count, Daily, TimesPerWeek, Weekdays
from habitboard.core.household import AvatarKind
from habitboard.core.streaks import DayStatus, Streak, Unit
from habitboard.service import Board, HabitToday, PersonToday


class HealthOut(BaseModel):
    status: str
    version: str


class HouseholdOut(BaseModel):
    name: str
    time_zone: str
    locale: str
    week_start: int = Field(description="First day of the week, where Monday is 0")


class AvatarOut(BaseModel):
    kind: AvatarKind
    value: str


class StreakOut(BaseModel):
    current: int
    longest: int
    unit: Unit

    @classmethod
    def of(cls, streak: Streak) -> "StreakOut":
        return cls(current=streak.current, longest=streak.longest, unit=streak.unit)


class PersonOut(BaseModel):
    id: int
    name: str
    color: str
    avatar: AvatarOut
    due_today: int = Field(description="Personal habits due today")
    done_today: int
    streak: StreakOut

    @classmethod
    def of(cls, item: PersonToday) -> "PersonOut":
        person = item.person
        return cls(
            id=person.id,
            name=person.name,
            color=person.color,
            avatar=AvatarOut(kind=person.avatar.kind, value=person.avatar.value),
            due_today=item.due,
            done_today=item.done,
            streak=StreakOut.of(item.streak),
        )


class DailyOut(BaseModel):
    kind: Literal["daily"] = "daily"


class WeekdaysOut(BaseModel):
    kind: Literal["weekdays"] = "weekdays"
    days: list[int] = Field(description="Weekdays, where Monday is 0")


class TimesPerWeekOut(BaseModel):
    kind: Literal["times_per_week"] = "times_per_week"
    times: int
    done_this_week: int


class CheckboxOut(BaseModel):
    kind: Literal["checkbox"] = "checkbox"
    target: int = 1


class CountOut(BaseModel):
    kind: Literal["count"] = "count"
    target: int
    unit: str


ScheduleOut = Annotated[DailyOut | WeekdaysOut | TimesPerWeekOut, Field(discriminator="kind")]
GoalOut = Annotated[CheckboxOut | CountOut, Field(discriminator="kind")]


class CompletionOut(BaseModel):
    id: str
    habit_id: int
    person_id: int
    day: date
    completed_at: datetime
    amount: int
    cancelled_at: datetime | None

    @classmethod
    def of(cls, item: Completion) -> "CompletionOut":
        return cls(
            id=item.id,
            habit_id=item.habit_id,
            person_id=item.person_id,
            day=item.habit_day,
            completed_at=item.completed_at,
            amount=item.amount,
            cancelled_at=item.cancelled_at,
        )


class DayOut(BaseModel):
    day: date
    status: DayStatus


class HabitOut(BaseModel):
    id: int
    name: str
    icon: str
    owner_id: int | None = Field(description="Null for a shared habit")
    schedule: ScheduleOut
    goal: GoalOut
    amount: int = Field(description="Total for today")
    status: DayStatus
    due_today: bool
    streak: StreakOut
    recent: list[DayOut] = Field(description="The last 7 days, ending today")
    completions: list[CompletionOut] = Field(description="Today's completions, oldest first")

    @classmethod
    def of(cls, item: HabitToday) -> "HabitOut":
        schedule: ScheduleOut
        match item.rule.schedule:
            case Daily():
                schedule = DailyOut()
            case Weekdays(days):
                schedule = WeekdaysOut(days=sorted(days))
            case TimesPerWeek(times):
                schedule = TimesPerWeekOut(times=times, done_this_week=item.done_this_week)
        goal: GoalOut
        match item.rule.goal:
            case Checkbox():
                goal = CheckboxOut()
            case Count(target, unit):
                goal = CountOut(target=target, unit=unit)
        return cls(
            id=item.habit.id,
            name=item.habit.name,
            icon=item.habit.icon,
            owner_id=item.habit.owner_id,
            schedule=schedule,
            goal=goal,
            amount=item.amount,
            status=item.status,
            due_today=item.due_today,
            streak=StreakOut.of(item.streak),
            recent=[DayOut(day=day, status=status) for day, status in item.recent],
            completions=[CompletionOut.of(c) for c in item.completions],
        )


class BoardOut(BaseModel):
    household: HouseholdOut
    day: date
    day_ends_at: datetime
    people: list[PersonOut]
    habits: list[HabitOut]

    @classmethod
    def of(cls, board: Board) -> "BoardOut":
        household = board.household
        return cls(
            household=HouseholdOut(
                name=household.name,
                time_zone=household.time_zone.key,
                locale=household.locale,
                week_start=household.week_start,
            ),
            day=board.day,
            day_ends_at=board.day_ends_at,
            people=[PersonOut.of(p) for p in board.people],
            habits=[HabitOut.of(h) for h in board.habits],
        )


class CompletionIn(BaseModel):
    id: str = Field(
        pattern=r"^[A-Za-z0-9_-]{8,64}$",
        description="A random ID chosen by the client. Repeating it is safe and counts once.",
    )
    habit_id: int
    person_id: int = Field(description="Who did it")
    amount: int = Field(default=1, ge=1, le=10_000)
    day: date | None = Field(default=None, description="A habit day from the last 7. Default today")


class ErrorOut(BaseModel):
    error: Literal["not_found", "not_allowed", "setup_required"]
    message: str
