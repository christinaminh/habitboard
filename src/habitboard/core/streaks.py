"""Outcomes and streaks, always calculated from completions."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import StrEnum
from itertools import pairwise, takewhile
from typing import NamedTuple

from habitboard.core.days import ONE_DAY
from habitboard.core.habits import Habit, Paused, Rule, TimesPerWeek, Weekdays

Totals = Mapping[date, int]


class Unit(StrEnum):
    DAY = "day"
    WEEK = "week"


class Outcome(StrEnum):
    MET = "met"
    MISSED = "missed"
    PENDING = "pending"
    """Still possible to meet."""
    NEUTRAL = "neutral"
    """Not met, but too short to be fair, such as the week a habit started."""


class DayStatus(StrEnum):
    DONE = "done"
    MISSED = "missed"
    PENDING = "pending"
    NOT_DUE = "not_due"


class Period(NamedTuple):
    """A day or week in which a habit was due."""

    start: date
    end: date
    unit: Unit
    outcome: Outcome


@dataclass(frozen=True)
class Streak:
    current: int
    longest: int
    unit: Unit


@dataclass(frozen=True)
class Consistency:
    """How many of the recent days, or weeks, a habit was due were done."""

    done: int
    due: int
    unit: Unit


CONSISTENCY_WINDOWS = {Unit.DAY: timedelta(days=30), Unit.WEEK: timedelta(weeks=8)}


def periods(habit: Habit, totals: Totals, today: date) -> list[Period]:
    """Return every period the habit has been due, oldest first, up to today."""
    result: list[Period] = []
    rules = _merge_weekly_changes(habit.rules)
    for index, rule in enumerate(rules):
        ends = [habit.archived_on] if habit.archived_on else []
        if index + 1 < len(rules):
            ends.append(rules[index + 1].effective_from - ONE_DAY)
        end = min(ends, default=None)
        if isinstance(rule.schedule, TimesPerWeek):
            result += _weekly_periods(rule, rule.schedule, end, totals, today)
        else:
            result += _daily_periods(habit, rule, end, totals, today)
    return result


def day_status(habit: Habit, day: date, totals: Totals, today: date) -> DayStatus:
    """Return how one day should look on the board or in the history."""
    rule = habit.rule_on(day)
    if rule is None or day > today:
        return DayStatus.NOT_DUE
    if _is_done(rule, day, totals):
        return DayStatus.DONE
    if habit.stops_on(day):
        return DayStatus.NOT_DUE
    if isinstance(rule.schedule, TimesPerWeek):
        if day != today:
            return DayStatus.NOT_DUE
        week_met = any(
            p.start <= day <= p.end and p.outcome is Outcome.MET
            for p in periods(habit, totals, today)
        )
        return DayStatus.NOT_DUE if week_met else DayStatus.PENDING
    if not _is_due(rule, day):
        return DayStatus.NOT_DUE
    return DayStatus.PENDING if day == today else DayStatus.MISSED


def is_due_today(habit: Habit, totals: Totals, today: date) -> bool:
    """Whether a habit belongs in today's list.

    A times-per-week habit is only due once it needs every day left in the week.
    """
    rule = habit.rule_on(today)
    if rule is None:
        return False
    if _is_done(rule, today, totals):
        return True
    if not isinstance(rule.schedule, TimesPerWeek):
        return _is_due(rule, today)
    this_week = periods(habit, totals, today)[-1]
    if this_week.outcome is not Outcome.PENDING:
        return False
    done = days_done_this_week(habit, totals, today)
    return done + (this_week.end - today).days < rule.schedule.times


def days_done_this_week(habit: Habit, totals: Totals, today: date) -> int:
    """Return how many days count towards this week's times-per-week target."""
    rule = habit.rule_on(today)
    if rule is None or not isinstance(rule.schedule, TimesPerWeek):
        return 0
    this_week = periods(habit, totals, today)[-1]
    return sum(_is_done(rule, day, totals) for day in _days(this_week.start, today))


def habit_streak(habit: Habit, totals: Totals, today: date) -> Streak:
    """Return the habit's streak in days, or in weeks for a times-per-week schedule.

    Switching between the two kinds of schedule starts a new streak.
    """
    history = periods(habit, totals, today)
    unit = history[-1].unit if history else Unit.DAY
    recent = list(takewhile(lambda p: p.unit is unit, reversed(history)))
    current, longest = _runs([p.outcome for p in reversed(recent)], unit)
    return Streak(current, longest, unit)


def consistency(habit: Habit, totals: Totals, today: date) -> Consistency:
    """Return how often the habit was done lately, which one bad day barely changes."""
    history = periods(habit, totals, today)
    unit = history[-1].unit if history else Unit.DAY
    since = today - CONSISTENCY_WINDOWS[unit]
    judged = [
        p.outcome
        for p in history
        if p.unit is unit and p.end > since and p.outcome in (Outcome.MET, Outcome.MISSED)
    ]
    return Consistency(judged.count(Outcome.MET), len(judged), unit)


def is_comeback(habit: Habit, totals: Totals, today: date) -> bool:
    """Whether today is the chance to pick a day-based habit up again after a single miss."""
    last = periods(habit, totals, today)[-3:]
    return [p.outcome for p in last] == [Outcome.MET, Outcome.MISSED, Outcome.PENDING] and all(
        p.unit is Unit.DAY for p in last
    )


def person_streak(habits: Iterable[tuple[Habit, Totals]], today: date) -> Streak:
    """Return a person's streak of days on which everything due was done.

    A weekly habit counts on the last day of its week. Days with nothing due are skipped.
    """
    by_day: dict[date, list[Outcome]] = {}
    for habit, totals in habits:
        for period in periods(habit, totals, today):
            if period.end <= today:
                by_day.setdefault(period.end, []).append(period.outcome)
    current, longest = _runs([_combine(by_day[day]) for day in sorted(by_day)], Unit.DAY)
    return Streak(current, longest, Unit.DAY)


def _is_done(rule: Rule, day: date, totals: Totals) -> bool:
    return not isinstance(rule.schedule, Paused) and totals.get(day, 0) >= rule.goal.target


def _is_due(rule: Rule, day: date) -> bool:
    match rule.schedule:
        case Weekdays(days):
            return day.weekday() in days
        case Paused():
            return False
    return True


def _days(start: date, end: date) -> list[date]:
    return [date.fromordinal(n) for n in range(start.toordinal(), end.toordinal() + 1)]


def _merge_weekly_changes(rules: Sequence[Rule]) -> list[Rule]:
    """Judge a week in which a weekly rule changed by its newest rule, not as two part-weeks."""
    merged = list(rules[:1])
    for previous, rule in pairwise(rules):
        old, new = previous.schedule, rule.schedule
        if (
            isinstance(old, TimesPerWeek)
            and isinstance(new, TimesPerWeek)
            and old.week_start == new.week_start
        ):
            start = max(new.week_of(rule.effective_from), merged[-1].effective_from)
            rule = replace(rule, effective_from=start)
            if start == merged[-1].effective_from:
                merged.pop()
        merged.append(rule)
    return merged


def _daily_periods(
    habit: Habit, rule: Rule, end: date | None, totals: Totals, today: date
) -> list[Period]:
    result = []
    for day in _days(rule.effective_from, min(end or today, today)):
        if not _is_due(rule, day):
            continue
        if _is_done(rule, day, totals):
            outcome = Outcome.MET
        elif habit.stops_on(day):
            outcome = Outcome.NEUTRAL
        elif day == today:
            outcome = Outcome.PENDING
        else:
            outcome = Outcome.MISSED
        result.append(Period(day, day, Unit.DAY, outcome))
    return result


def _weekly_periods(
    rule: Rule, schedule: TimesPerWeek, end: date | None, totals: Totals, today: date
) -> list[Period]:
    result = []
    week = schedule.week_of(rule.effective_from)
    while week <= today and (end is None or week <= end):
        week_end = week + 6 * ONE_DAY
        first = max(week, rule.effective_from)
        last = min(week_end, end) if end else week_end
        if first <= today:
            days = _days(first, last)
            done = sum(_is_done(rule, day, totals) for day in days if day <= today)
            left = sum(day >= today and not _is_done(rule, day, totals) for day in days)
            is_partial = first > week or last < week_end
            if done >= schedule.times:
                outcome = Outcome.MET
            elif done + left >= schedule.times:
                outcome = Outcome.PENDING
            else:
                outcome = Outcome.NEUTRAL if is_partial else Outcome.MISSED
            result.append(Period(first, last, Unit.WEEK, outcome))
        week += 7 * ONE_DAY
    return result


def _combine(outcomes: Sequence[Outcome]) -> Outcome:
    for outcome in (Outcome.MISSED, Outcome.PENDING, Outcome.MET):
        if outcome in outcomes:
            return outcome
    return Outcome.NEUTRAL


def _runs(outcomes: Iterable[Outcome], unit: Unit) -> tuple[int, int]:
    """Return the current and longest runs of MET.

    One missed day in a row is forgiven, because it does little harm to a habit. A missed week is
    not.
    """
    allowed = 1 if unit is Unit.DAY else 0
    current = longest = misses = 0
    for outcome in outcomes:
        if outcome is Outcome.MET:
            current += 1
            misses = 0
            longest = max(longest, current)
        elif outcome is Outcome.MISSED:
            misses += 1
            if misses > allowed:
                current = 0
    return current, longest
