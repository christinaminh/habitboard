"""The JSON shapes of the REST API."""

from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from habitboard.core.encouragement import Encouragement
from habitboard.core.habits import (
    Checkbox,
    Completion,
    Count,
    Daily,
    Goal,
    Paused,
    Schedule,
    TimeOfDay,
    TimesPerWeek,
    Weekdays,
)
from habitboard.core.household import AvatarKind
from habitboard.core.reasons import STUDIES, Topic
from habitboard.core.screens import Night, NightMode, Screen
from habitboard.core.streaks import Consistency, DayStatus, Streak, Unit
from habitboard.core.timing import Suggestion
from habitboard.service import Board, HabitHistory, HabitToday, PersonToday, Progress


class HealthOut(BaseModel):
    status: str
    version: str


class HouseholdOut(BaseModel):
    name: str
    time_zone: str
    day_reset: time = Field(description="When a new day starts")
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


class ConsistencyOut(BaseModel):
    done: int
    due: int = Field(description="Of the last 30 days, or 8 weeks, those it was due")
    unit: Unit

    @classmethod
    def of(cls, item: Consistency) -> "ConsistencyOut":
        return cls(done=item.done, due=item.due, unit=item.unit)


class PersonOut(BaseModel):
    id: int
    name: str
    color: str
    avatar: AvatarOut
    due_today: int = Field(description="Habits due today, including shared ones")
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


class DailyModel(BaseModel):
    kind: Literal["daily"] = "daily"


class WeekdaysModel(BaseModel):
    kind: Literal["weekdays"] = "weekdays"
    days: list[Annotated[int, Field(ge=0, le=6)]] = Field(
        min_length=1, description="Weekdays, where Monday is 0"
    )


class TimesPerWeekModel(BaseModel):
    kind: Literal["times_per_week"] = "times_per_week"
    times: int = Field(ge=1, le=7)


class CheckboxModel(BaseModel):
    kind: Literal["checkbox"] = "checkbox"
    target: Literal[1] = 1


class CountModel(BaseModel):
    kind: Literal["count"] = "count"
    target: int = Field(ge=1, le=10_000)
    unit: str = Field(max_length=30)


ScheduleModel = Annotated[
    DailyModel | WeekdaysModel | TimesPerWeekModel, Field(discriminator="kind")
]
GoalModel = Annotated[CheckboxModel | CountModel, Field(discriminator="kind")]


def schedule_out(schedule: Schedule) -> ScheduleModel:
    match schedule:
        case Daily():
            return DailyModel()
        case Weekdays(days):
            return WeekdaysModel(days=sorted(days))
        case TimesPerWeek(times):
            return TimesPerWeekModel(times=times)
        case Paused():
            raise ValueError("a habit is never paused by its newest rule")


def goal_out(goal: Goal) -> GoalModel:
    match goal:
        case Checkbox():
            return CheckboxModel()
        case Count(target, unit):
            return CountModel(target=target, unit=unit)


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


class StudyOut(BaseModel):
    """A study that shows why a habit is worth keeping."""

    topic: Topic
    source: str = Field(description="Where it was published, and when")
    url: str

    @classmethod
    def of(cls, topic: Topic) -> "StudyOut | None":
        study = STUDIES.get(topic)
        return cls(topic=topic, source=study.source, url=study.url) if study else None


class ProgressOut(BaseModel):
    """How one person is doing with a habit."""

    person_id: int
    amount: int = Field(description="Total for today")
    status: DayStatus
    due_today: bool
    done_this_week: int = Field(description="Days done, for a times-per-week schedule")
    streak: StreakOut
    consistency: ConsistencyOut
    encouragement: Encouragement | None = Field(
        description="A kind word to show, on at most one habit per person"
    )
    was_missed: bool = Field(description="Still to be done today, and missed the last time")
    why: str = Field(description="Why it matters to them, in their own words")
    ask_why: bool = Field(
        description="Missed a few times in a row without a reason. At most one habit per person"
    )
    recent: list[DayOut] = Field(description="The last 7 days, ending today")
    completions: list[CompletionOut] = Field(description="Today's completions, oldest first")

    @classmethod
    def of(cls, item: Progress) -> "ProgressOut":
        return cls(
            person_id=item.person_id,
            amount=item.amount,
            status=item.status,
            due_today=item.due_today,
            done_this_week=item.done_this_week,
            streak=StreakOut.of(item.streak),
            consistency=ConsistencyOut.of(item.consistency),
            encouragement=item.encouragement,
            was_missed=item.was_missed,
            why=item.why,
            ask_why=item.ask_why,
            recent=[DayOut(day=day, status=status) for day, status in item.recent],
            completions=[CompletionOut.of(c) for c in item.completions],
        )


class HabitOut(BaseModel):
    id: int
    name: str
    icon: str
    owner_id: int | None = Field(
        description="Null for a shared habit, which everyone does themselves"
    )
    parent_id: int | None = Field(description="The habit this is a subtask of")
    time_of_day: TimeOfDay
    cue: str = Field(description="What it follows, such as After breakfast")
    small_step: str = Field(description="The smallest version that still counts, such as One page")
    study: StudyOut | None = Field(description="To show after a miss")
    schedule: ScheduleModel
    goal: GoalModel
    people: list[ProgressOut] = Field(
        description="Everyone who does it: the owner, or each person if it is shared"
    )

    @classmethod
    def of(cls, item: HabitToday) -> "HabitOut":
        return cls(
            id=item.habit.id,
            name=item.habit.name,
            icon=item.habit.icon,
            owner_id=item.habit.owner_id,
            parent_id=item.habit.parent_id,
            time_of_day=item.habit.time_of_day,
            cue=item.habit.cue,
            small_step=item.habit.small_step,
            study=StudyOut.of(item.habit.study_topic),
            schedule=schedule_out(item.rule.schedule),
            goal=goal_out(item.rule.goal),
            people=[ProgressOut.of(p) for p in item.people],
        )


class NightModel(BaseModel):
    """What a screen does at night, in the household's time zone."""

    mode: NightMode
    starts_at: time = Field(description="Such as 22:00")
    ends_at: time = Field(description="If this is the same as starts_at, it is always night")

    @classmethod
    def of(cls, night: Night) -> "NightModel":
        return cls(mode=night.mode, starts_at=night.starts_at, ends_at=night.ends_at)

    def to_night(self) -> Night:
        starts, ends = (
            moment.replace(second=0, microsecond=0, tzinfo=None)
            for moment in (self.starts_at, self.ends_at)
        )
        return Night(self.mode, starts, ends)


class ScreenOut(BaseModel):
    id: int
    slug: str = Field(description="Used in the screen's address, /screen/{slug}")
    name: str
    default_person_id: int | None = Field(description="Null shows everyone")
    idle_seconds: int = Field(description="Time without a touch before the default view returns")
    night: NightModel | None = Field(description="Null if the board does not manage displays")

    @classmethod
    def of(cls, screen: Screen, manage_displays: bool = True) -> "ScreenOut":
        return cls(
            id=screen.id,
            slug=screen.slug,
            name=screen.name,
            default_person_id=screen.default_person_id,
            idle_seconds=screen.idle_seconds,
            night=NightModel.of(screen.night) if manage_displays else None,
        )


class ScreenIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=40)
    default_person_id: int | None = None


class OrderIn(BaseModel):
    ids: list[int] = Field(max_length=1000, description="In the order to show them")


class MoveModel(BaseModel):
    habit_id: int
    parent_id: int | None = Field(description="Null makes it a habit of its own")


class HabitOrderIn(OrderIn):
    move: MoveModel | None = Field(
        default=None, description="A habit that becomes a subtask, or stops being one"
    )


class SuggestionOut(BaseModel):
    id: str
    habit_id: int
    time_of_day: TimeOfDay = Field(description="When the habit is usually done")
    before_habit_id: int | None = Field(description="Set if it only needs to move up the list")
    days: int
    of_days: int

    @classmethod
    def of(cls, item: Suggestion) -> "SuggestionOut":
        return cls(
            id=item.key,
            habit_id=item.habit_id,
            time_of_day=item.time_of_day,
            before_habit_id=item.before_id,
            days=item.days,
            of_days=item.of_days,
        )


class BoardOut(BaseModel):
    revision: int = Field(description="Goes up with every change")
    household: HouseholdOut
    day: date
    day_ends_at: datetime
    people: list[PersonOut]
    habits: list[HabitOut] = Field(description="In the order they are done during a day")
    screens: list[ScreenOut]
    suggestions: list[SuggestionOut] = Field(description="Better places for habits in the day")

    @classmethod
    def of(cls, board: Board, manage_displays: bool = True) -> "BoardOut":
        household = board.household
        return cls(
            revision=board.revision,
            household=HouseholdOut(
                name=household.name,
                time_zone=household.time_zone.key,
                day_reset=household.day_reset,
                locale=household.locale,
                week_start=household.week_start,
            ),
            day=board.day,
            day_ends_at=board.day_ends_at,
            people=[PersonOut.of(p) for p in board.people],
            habits=[HabitOut.of(h) for h in board.habits],
            screens=[ScreenOut.of(s, manage_displays) for s in board.screens],
            suggestions=[SuggestionOut.of(s) for s in board.suggestions],
        )


class CompletionIn(BaseModel):
    id: str = Field(
        pattern=r"^[A-Za-z0-9_-]{8,64}$",
        description="A random ID chosen by the client. Repeating it is safe and counts once.",
    )
    habit_id: int
    person_id: int = Field(description="Who did it")
    amount: int = Field(default=1, ge=1, le=10_000)
    day: date | None = Field(
        default=None, description="A habit day from the last 7, or any for an admin. Default today"
    )


class ErrorOut(BaseModel):
    error: Literal[
        "not_found",
        "not_allowed",
        "setup_required",
        "login_required",
        "wrong_password",
        "too_many_attempts",
        "wrong_origin",
    ]
    message: str


class HistoryDayOut(BaseModel):
    day: date
    status: DayStatus
    amount: int
    can_edit: bool = Field(description="Older days can only be changed when logged in")


class HabitHistoryOut(BaseModel):
    habit_id: int
    name: str
    icon: str
    parent_id: int | None = Field(description="The habit this is a subtask of")
    goal: GoalModel
    archived: bool
    streak: StreakOut
    consistency: ConsistencyOut
    days: list[HistoryDayOut]

    @classmethod
    def of(cls, item: HabitHistory) -> "HabitHistoryOut":
        return cls(
            habit_id=item.habit.id,
            name=item.habit.name,
            icon=item.habit.icon,
            parent_id=item.habit.parent_id,
            goal=goal_out(item.habit.rules[-1].goal),
            archived=item.habit.archived_on is not None,
            streak=StreakOut.of(item.streak),
            consistency=ConsistencyOut.of(item.consistency),
            days=[
                HistoryDayOut(day=d.day, status=d.status, amount=d.amount, can_edit=d.can_edit)
                for d in item.days
            ],
        )


class WhyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    why: str = Field(max_length=80, description="In their own words. Empty removes it")


class AmountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: int = Field(ge=0, le=100_000, description="The day's total. 0 means not done")
