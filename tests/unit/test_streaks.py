from dataclasses import replace
from datetime import date, timedelta

import pytest

from habitboard.core.habits import (
    Checkbox,
    Count,
    Daily,
    Goal,
    Habit,
    Paused,
    Rule,
    Schedule,
    TimesPerWeek,
    Weekdays,
)
from habitboard.core.household import Person
from habitboard.core.streaks import (
    Consistency,
    DayStatus,
    Outcome,
    Streak,
    Unit,
    consistency,
    day_status,
    days_done_this_week,
    habit_streak,
    is_comeback,
    is_due_today,
    periods,
    person_streak,
)

MONDAY = date(2026, 6, 1)
SUNDAY_FIRST = 6


def day(offset: int) -> date:
    return MONDAY + timedelta(days=offset)


def done(*offsets: int, amount: int = 1) -> dict[date, int]:
    return {day(n): amount for n in offsets}


def habit(
    schedule: Schedule, goal: Goal | None = None, start: int = 0, archived: int | None = None
) -> Habit:
    rule = Rule(day(start), schedule, goal or Checkbox())
    return Habit(1, "Stretch", 1, (rule,), archived_on=None if archived is None else day(archived))


def outcomes(h: Habit, totals: dict[date, int], today: int) -> list[Outcome]:
    return [p.outcome for p in periods(h, totals, day(today))]


class TestDaySchedules:
    def test_today_does_not_break_a_streak_until_it_is_over(self) -> None:
        h = habit(Daily())

        assert habit_streak(h, done(0, 1, 2), day(3)) == Streak(3, 3, Unit.DAY)
        assert habit_streak(h, done(0, 1, 2, 3), day(3)) == Streak(4, 4, Unit.DAY)
        assert habit_streak(h, done(0, 1, 2), day(5)) == Streak(0, 3, Unit.DAY)

    def test_one_missed_day_is_forgiven(self) -> None:
        assert habit_streak(habit(Daily()), done(0, 1), day(3)) == Streak(2, 2, Unit.DAY)
        assert habit_streak(habit(Daily()), done(0, 1, 3), day(3)) == Streak(3, 3, Unit.DAY)

    def test_two_missed_days_in_a_row_end_the_streak(self) -> None:
        assert habit_streak(habit(Daily()), done(0, 1, 4), day(4)) == Streak(1, 2, Unit.DAY)

    def test_comeback_only_after_a_single_miss(self) -> None:
        h = habit(Daily())

        assert is_comeback(h, done(0, 1), day(3))
        assert not is_comeback(h, done(0, 1, 3), day(3))
        assert not is_comeback(h, done(0, 1), day(4))
        assert not is_comeback(h, done(0, 1), day(2))

    def test_consistency_counts_recent_days_that_were_due(self) -> None:
        h = habit(Daily())

        assert consistency(h, done(0, 1, 3), day(4)) == Consistency(3, 4, Unit.DAY)
        assert consistency(h, done(*range(35)), day(40)) == Consistency(24, 29, Unit.DAY)
        assert consistency(habit(TimesPerWeek(1)), done(0, 8), day(16)).due == 2

    def test_filling_in_a_missed_day_restores_the_streak(self) -> None:
        assert habit_streak(habit(Daily()), done(0, 1, 2, 3), day(3)).current == 4

    def test_days_off_neither_break_nor_extend(self) -> None:
        h = habit(Weekdays(frozenset({0, 2, 4})))

        assert habit_streak(h, done(0, 2, 4), day(7)).current == 3
        assert habit_streak(h, done(0, 1, 2, 4), day(7)).current == 3

    def test_new_habit(self) -> None:
        assert habit_streak(habit(Daily()), {}, day(0)) == Streak(0, 0, Unit.DAY)

    def test_habit_that_has_not_started(self) -> None:
        assert habit_streak(habit(Daily(), start=5), {}, day(0)) == Streak(0, 0, Unit.DAY)


class TestCounts:
    def test_partial_amount_is_not_done(self) -> None:
        h = habit(Daily(), Count(8, "glasses"))

        assert day_status(h, day(0), done(0, amount=7), day(1)) is DayStatus.MISSED
        assert day_status(h, day(0), done(0, amount=8), day(1)) is DayStatus.DONE
        assert day_status(h, day(0), done(0, amount=9), day(1)) is DayStatus.DONE


class TestTimesPerWeek:
    def test_streak_counts_weeks(self) -> None:
        h = habit(TimesPerWeek(3))
        totals = done(0, 2, 4, 7, 8, 9, 14)

        assert habit_streak(h, totals, day(14)) == Streak(2, 2, Unit.WEEK)

    def test_missed_only_once_the_target_is_out_of_reach(self) -> None:
        h = habit(TimesPerWeek(3))

        assert outcomes(h, done(0), today=5) == [Outcome.PENDING]
        assert outcomes(h, done(0), today=6) == [Outcome.MISSED]
        assert outcomes(h, done(0, 5), today=6) == [Outcome.PENDING]

    def test_week_can_be_met_early(self) -> None:
        h = habit(TimesPerWeek(2))

        assert outcomes(h, done(0, 1), today=1) == [Outcome.MET]
        assert day_status(h, day(2), done(0, 1), day(2)) is DayStatus.NOT_DUE

    def test_first_day_of_the_week_groups_the_days(self) -> None:
        totals = done(6, 7)

        assert outcomes(habit(TimesPerWeek(2, SUNDAY_FIRST), start=6), totals, today=12) == [
            Outcome.MET
        ]
        assert outcomes(habit(TimesPerWeek(2)), totals, today=14)[:2] == [Outcome.MISSED] * 2

    def test_starting_midweek_is_not_a_miss(self) -> None:
        h = habit(TimesPerWeek(5), start=4)

        assert outcomes(h, done(4), today=7) == [Outcome.NEUTRAL, Outcome.PENDING]
        assert outcomes(habit(TimesPerWeek(2), start=4), done(4, 5), today=7)[0] is Outcome.MET

    def test_past_days_are_not_shown_as_missed(self) -> None:
        h = habit(TimesPerWeek(3))

        assert day_status(h, day(1), done(0), day(2)) is DayStatus.NOT_DUE
        assert day_status(h, day(2), done(0), day(2)) is DayStatus.PENDING


class TestDueToday:
    def test_day_schedules(self) -> None:
        h = habit(Weekdays(frozenset({0})))

        assert is_due_today(h, {}, day(0))
        assert not is_due_today(h, {}, day(1))
        assert is_due_today(h, done(1), day(1))

    def test_weekly_is_due_only_when_every_day_left_is_needed(self) -> None:
        h = habit(TimesPerWeek(3))

        assert not is_due_today(h, done(0), day(4))
        assert is_due_today(h, done(0), day(5))
        assert is_due_today(h, done(0, 4), day(4))
        assert not is_due_today(h, done(0), day(6))
        assert not is_due_today(h, done(0, 1, 2), day(6))

    def test_days_done_this_week(self) -> None:
        assert days_done_this_week(habit(TimesPerWeek(3)), done(0, 6, 7, 8), day(9)) == 2
        assert days_done_this_week(habit(Daily()), done(0), day(0)) == 0


class TestRuleChanges:
    def test_new_target_does_not_change_past_days(self) -> None:
        h = Habit(
            1,
            "Water",
            1,
            (Rule(day(0), Daily(), Count(2)), Rule(day(2), Daily(), Count(8))),
        )
        totals = {day(0): 2, day(1): 2, day(2): 8}

        assert habit_streak(h, totals, day(2)).current == 3
        assert day_status(h, day(1), totals, day(2)) is DayStatus.DONE

    def test_weekly_change_applies_to_the_whole_current_week(self) -> None:
        h = Habit(
            1,
            "Run",
            1,
            (
                Rule(day(0), TimesPerWeek(2), Checkbox()),
                Rule(day(9), TimesPerWeek(3), Checkbox()),
            ),
        )

        assert outcomes(h, done(0, 1, 7, 8), today=9) == [Outcome.MET, Outcome.PENDING]
        assert habit_streak(h, done(0, 1, 7, 8, 9), day(9)).current == 2

    def test_two_weekly_changes_in_one_week(self) -> None:
        h = Habit(
            1,
            "Run",
            1,
            tuple(
                Rule(day(n), TimesPerWeek(times), Checkbox())
                for n, times in [(0, 1), (8, 5), (9, 2)]
            ),
        )

        assert outcomes(h, done(0, 7, 8), today=13) == [Outcome.MET, Outcome.MET]

    def test_switching_between_days_and_weeks_starts_a_new_streak(self) -> None:
        h = Habit(
            1,
            "Run",
            1,
            (Rule(day(0), Daily(), Checkbox()), Rule(day(7), TimesPerWeek(1), Checkbox())),
        )

        assert habit_streak(h, done(*range(8)), day(7)) == Streak(1, 1, Unit.WEEK)

    def test_archiving_stops_the_clock(self) -> None:
        h = habit(Daily(), archived=2)

        assert habit_streak(h, done(0, 1), day(30)) == Streak(2, 2, Unit.DAY)
        assert day_status(h, day(3), {}, day(30)) is DayStatus.NOT_DUE
        weekly = habit(TimesPerWeek(3), archived=8)
        assert outcomes(weekly, done(0, 1, 2), today=30) == [Outcome.MET, Outcome.NEUTRAL]


class TestPeople:
    def test_person_streak_needs_everything_due(self) -> None:
        stretch, read = habit(Daily()), habit(Weekdays(frozenset({0, 2})))

        full = [(stretch, done(0, 1, 2)), (read, done(0, 2))]
        assert person_streak(full, day(3)) == Streak(3, 3, Unit.DAY)
        gap = [(stretch, done(0, 1, 2)), (read, done(0))]
        assert person_streak(gap, day(3)) == Streak(2, 2, Unit.DAY)
        assert person_streak(gap, day(4)) == Streak(0, 2, Unit.DAY)

    def test_missed_week_counts_on_its_last_day(self) -> None:
        habits = [(habit(Daily()), done(*range(9))), (habit(TimesPerWeek(2)), done(0))]

        assert person_streak(habits, day(5)).current == 6
        assert person_streak(habits, day(8)) == Streak(8, 8, Unit.DAY)

    def test_nobody_has_habits(self) -> None:
        assert person_streak([], day(0)) == Streak(0, 0, Unit.DAY)


class TestPauses:
    @staticmethod
    def paused(schedule: Schedule, *, first: int, resumed: int) -> Habit:
        starts = [(0, schedule), (first, Paused()), (resumed, schedule)]
        rules = tuple(Rule(day(n), what, Checkbox()) for n, what in starts)
        return Habit(1, "Stretch", 1, rules)

    def test_streak_continues_after_a_pause(self) -> None:
        stretch = self.paused(Daily(), first=3, resumed=10)

        assert habit_streak(stretch, done(0, 1, 2, 10, 11), day(11)).current == 5
        assert day_status(stretch, day(5), {}, day(11)) is DayStatus.NOT_DUE

    def test_last_day_before_a_pause_is_not_missed(self) -> None:
        stretch = self.paused(Daily(), first=3, resumed=10)

        assert day_status(stretch, day(2), done(0, 1), day(11)) is DayStatus.NOT_DUE
        assert habit_streak(stretch, done(0, 1, 10), day(10)).current == 3

    def test_part_weeks_around_a_pause_do_not_count_as_missed(self) -> None:
        run = self.paused(TimesPerWeek(2), first=8, resumed=18)

        assert habit_streak(run, done(0, 1, 21, 22), day(22)).current == 2


class TestForPerson:
    ada = Person(1, "Ada", "#336699")
    shared = Habit(1, "Stretch", None, (Rule(day(0), Daily(), Checkbox()),))

    def test_personal_habit_is_only_for_its_owner(self) -> None:
        personal = replace(self.shared, owner_id=2)

        assert personal.for_person(self.ada) is None
        assert self.shared.for_person(self.ada) == self.shared

    def test_personal_habit_keeps_days_before_joining(self) -> None:
        personal = replace(self.shared, owner_id=1)

        assert personal.for_person(replace(self.ada, joined_on=day(3))) == personal

    def test_joining_later_misses_nothing(self) -> None:
        late = self.shared.for_person(replace(self.ada, joined_on=day(3)))

        assert late
        assert day_status(late, day(2), {}, day(5)) is DayStatus.NOT_DUE
        assert day_status(late, day(3), {}, day(5)) is DayStatus.MISSED
        assert habit_streak(late, done(3, 4), day(5)).current == 2

    def test_joining_keeps_later_rule_changes(self) -> None:
        rules = tuple(Rule(day(n), Daily(), Count(n + 1)) for n in (0, 2, 6))
        late = replace(self.shared, rules=rules).for_person(replace(self.ada, joined_on=day(4)))

        assert late
        assert late.rules == (replace(rules[1], effective_from=day(4)), rules[2])

    def test_joining_after_a_habit_was_archived(self) -> None:
        archived = replace(self.shared, archived_on=day(2))

        assert archived.for_person(replace(self.ada, joined_on=day(3))) is None


@pytest.mark.parametrize(
    "make",
    [
        lambda: Weekdays(frozenset()),
        lambda: Weekdays(frozenset({7})),
        lambda: TimesPerWeek(0),
        lambda: TimesPerWeek(8),
        lambda: TimesPerWeek(1, 7),
        lambda: Count(0),
        lambda: Habit(1, "x", None, ()),
        lambda: Habit(1, "x", None, (Rule(day(0), Daily(), Checkbox()),) * 2),
    ],
)
def test_rejects_invalid_values(make: object) -> None:
    assert callable(make)
    with pytest.raises(ValueError):
        make()
