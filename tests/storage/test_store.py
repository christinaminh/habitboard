from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from habitboard.core.habits import (
    Checkbox,
    Completion,
    Count,
    Daily,
    Goal,
    Rule,
    Schedule,
    TimesPerWeek,
    Weekdays,
    totals_by_day,
)
from habitboard.core.household import Avatar, AvatarKind, Household
from habitboard.core.streaks import habit_streak
from habitboard.storage.store import NotAllowedError, NotFoundError, Store

TODAY = date(2026, 6, 10)
NOW = datetime(2026, 6, 10, 12, tzinfo=UTC)
CHECKBOX = Rule(TODAY - timedelta(days=5), Daily(), Checkbox())
WATER = Rule(TODAY - timedelta(days=5), Daily(), Count(8, "glasses"))


def tap(key: str, habit_id: int, person_id: int, day: date = TODAY) -> Completion:
    return Completion(key, habit_id, person_id, day, NOW)


def test_household_is_empty_until_setup(store: Store) -> None:
    assert store.household() is None

    household = Household("Demo", ZoneInfo("Europe/Berlin"), time(4, 30), "de-DE", 0)
    store.save_household(household)
    assert store.household() == household

    store.save_household(replace(household, name="Renamed"))
    assert store.household() == replace(household, name="Renamed")


def test_people_can_be_archived_and_restored(store: Store) -> None:
    ada = store.add_person("Ada", "#336699", Avatar(AvatarKind.EMOJI, "🦊"), sort_order=2)
    bo = store.add_person("Bo", "#993366", sort_order=1)
    assert store.people() == [bo, ada]

    store.update_person(replace(ada, archived_at=NOW))
    assert store.people() == [bo]
    assert store.people(include_archived=True) == [bo, replace(ada, archived_at=NOW)]

    store.update_person(ada)
    assert store.people() == [bo, ada]


@pytest.mark.parametrize(
    "schedule", [Daily(), Weekdays(frozenset({0, 6})), TimesPerWeek(3, week_start=6)]
)
@pytest.mark.parametrize("goal", [Checkbox(), Count(8, "glasses")])
def test_habits_round_trip(store: Store, schedule: Schedule, goal: Goal) -> None:
    habit = store.add_habit("Water", None, Rule(TODAY, schedule, goal), icon="💧", sort_order=3)

    assert store.habit(habit.id) == habit
    assert store.habits() == [habit]


def test_archived_habits_keep_their_history(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Stretch", person.id, CHECKBOX)
    store.record(tap("a", habit.id, person.id))

    store.update_habit(replace(habit, archived_on=TODAY))

    assert store.habits() == []
    assert [h.id for h in store.habits(include_archived=True)] == [habit.id]
    assert len(store.completions(habit_id=habit.id)) == 1
    with pytest.raises(NotAllowedError):
        store.record(tap("b", habit.id, person.id, TODAY + timedelta(days=1)))


def test_rule_change_keeps_earlier_rules(store: Store) -> None:
    habit = store.add_habit("Water", None, WATER)

    store.change_rule(habit.id, TODAY, Daily(), Count(4))
    changed = store.change_rule(habit.id, TODAY, Daily(), Count(6))

    assert changed.rules == (WATER, Rule(TODAY, Daily(), Count(6)))
    with pytest.raises(NotAllowedError):
        store.change_rule(habit.id, TODAY - timedelta(days=1), Daily(), Count(2))


def test_retried_tap_counts_once(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Water", person.id, WATER)

    for key in ("a", "a", "b"):
        store.record(tap(key, habit.id, person.id))

    assert totals_by_day(store.completions()) == {TODAY: 2}


def test_many_taps_are_saved_together_or_not_at_all(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Water", person.id, WATER)
    good, bad = tap("a", habit.id, person.id), tap("b", 99, person.id)

    with pytest.raises(NotFoundError):
        store.record_all([good, bad])
    assert store.completions() == []


def test_late_retry_does_not_undo_an_undo(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Water", person.id, WATER)
    store.record(tap("a", habit.id, person.id))

    cancelled = store.cancel("a", NOW)
    assert store.cancel("a", NOW + timedelta(hours=1)) == cancelled
    assert store.record(tap("a", habit.id, person.id)) == cancelled
    assert store.completions() == []


def test_checkbox_tapped_on_many_screens_at_once(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Read", None, CHECKBOX)

    with ThreadPoolExecutor(8) as pool:
        taps = [tap(f"screen-{n}", habit.id, person.id) for n in range(16)]
        results = list(pool.map(store.record, taps))

    assert len({result.id for result in results}) == 1
    assert len(store.completions()) == 1


def test_counts_from_many_screens_all_arrive(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Water", None, WATER)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(store.record, [tap(str(n), habit.id, person.id) for n in range(16)]))

    assert totals_by_day(store.completions()) == {TODAY: 16}


def test_checkbox_can_be_done_again_after_undo(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Stretch", person.id, CHECKBOX)
    store.record(tap("a", habit.id, person.id))
    store.cancel("a", NOW)

    assert store.record(tap("b", habit.id, person.id)).id == "b"


def test_who_can_complete_what(store: Store) -> None:
    ada, bo = store.add_person("Ada", "#336699"), store.add_person("Bo", "#993366")
    personal = store.add_habit("Stretch", ada.id, CHECKBOX)
    shared = store.add_habit("Read", None, CHECKBOX)

    with pytest.raises(NotAllowedError):
        store.record(tap("a", personal.id, bo.id))
    for key, person in (("b", bo), ("b2", ada)):
        assert store.record(tap(key, shared.id, person.id)).person_id == person.id
    assert store.daily_totals() == {(shared.id, p.id): {TODAY: 1} for p in (ada, bo)}

    store.update_person(replace(ada, archived_at=NOW))
    with pytest.raises(NotAllowedError):
        store.record(tap("c", personal.id, ada.id))


def test_unknown_ids(store: Store) -> None:
    person = store.add_person("Ada", "#336699")

    with pytest.raises(NotFoundError):
        store.habit(99)
    with pytest.raises(NotFoundError):
        store.add_habit("Stretch", 99, CHECKBOX)
    with pytest.raises(NotFoundError):
        store.record(tap("a", 99, person.id))
    with pytest.raises(NotFoundError):
        store.cancel("missing", NOW)
    with pytest.raises(NotFoundError):
        store.update_person(replace(person, id=99))
    assert store.habits() == []


def test_moments_are_stored_in_utc(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Stretch", person.id, CHECKBOX)
    local = datetime(2026, 6, 10, 1, 30, tzinfo=timezone(timedelta(hours=-7)))

    store.record(replace(tap("a", habit.id, person.id), completed_at=local))

    [saved] = store.completions()
    assert saved.completed_at == local
    assert saved.completed_at.utcoffset() == timedelta(0)


def test_time_zone_change_does_not_move_past_days(store: Store) -> None:
    person = store.add_person("Ada", "#336699")
    habit = store.add_habit("Stretch", person.id, CHECKBOX)
    home = Household("Demo", ZoneInfo("America/New_York"))
    for n in range(3):
        moment = NOW - timedelta(days=n)
        store.record(
            Completion(str(n), habit.id, person.id, home.clock.day_of(moment), moment),
        )
    before = habit_streak(habit, totals_by_day(store.completions()), TODAY)

    store.save_household(replace(home, time_zone=ZoneInfo("Pacific/Kiritimati")))

    assert before.current == 3
    assert habit_streak(habit, totals_by_day(store.completions()), TODAY) == before
