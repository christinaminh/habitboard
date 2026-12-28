"""A made-up household for screenshots, development and trying Habitboard out."""

import random
from dataclasses import replace
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from habitboard.core.habits import (
    Checkbox,
    Completion,
    Count,
    Daily,
    Goal,
    Rule,
    Schedule,
    TimeOfDay,
    TimesPerWeek,
    Weekdays,
)
from habitboard.core.household import Avatar, AvatarKind, Household
from habitboard.storage.store import Store

HISTORY_DAYS = 70


def load_demo(
    store: Store, now: datetime | None = None, household: Household | None = None
) -> None:
    """Fill an empty store with people, habits and ten weeks of history."""
    now = now or datetime.now(UTC)
    household = household or Household("Demo household", ZoneInfo("America/New_York"))
    today = household.clock.day_of(now)
    start = today - timedelta(days=HISTORY_DAYS)
    store.save_household(household)

    ada = store.add_person("Ada", "#0f766e", Avatar(AvatarKind.EMOJI, "🦊"), 1).id
    bo = store.add_person("Bo", "#b4451f", Avatar(), 2).id
    kit = store.add_person("Kit", "#6d3fb0", Avatar(AvatarKind.EMOJI, "🐙"), 3).id

    # Name, icon, owner (None is shared), schedule, goal, chance of doing it on a day, when it is
    # planned, and the hour it is really done. Vitamins do not match, which leads to a suggestion.
    weekday = Weekdays(frozenset(range(5)))
    three_times = TimesPerWeek(3, household.week_start)
    four_times = TimesPerWeek(4, household.week_start)
    habits: list[tuple[str, str, int | None, Schedule, Goal, float, TimeOfDay, int]] = [
        ("Stretch", "🧘", None, Daily(), Checkbox(), 0.95, TimeOfDay.MORNING, 7),
        ("Take vitamins", "💊", bo, Daily(), Checkbox(), 0.95, TimeOfDay.MORNING, 21),
        ("Practice Spanish", "💬", ada, Daily(), Checkbox(), 0.9, TimeOfDay.AFTERNOON, 13),
        ("Homework", "✏️", kit, weekday, Checkbox(), 0.9, TimeOfDay.AFTERNOON, 16),
        ("Exercise", "🏃", None, three_times, Checkbox(), 0.55, TimeOfDay.EVENING, 17),
        ("Practice guitar", "🎸", bo, four_times, Checkbox(), 0.6, TimeOfDay.EVENING, 18),
        ("Read 20 minutes", "📖", None, Daily(), Checkbox(), 0.85, TimeOfDay.EVENING, 20),
        ("Lights out by 9", "🌙", kit, Daily(), Checkbox(), 0.8, TimeOfDay.EVENING, 20),
        ("Journal", "📓", ada, four_times, Checkbox(), 0.65, TimeOfDay.NIGHT, 21),
        ("Drink water", "💧", None, Daily(), Count(8, "glasses"), 0.9, TimeOfDay.ANY, 9),
    ]
    cues = {"Stretch": "After waking up", "Read 20 minutes": "After dinner"}
    small = {"Stretch": "One stretch", "Read 20 minutes": "One page"}
    why = {("Practice guitar", bo): "To play at the summer party", ("Stretch", bo): "A calmer back"}
    # What has been done so far today
    now_done = {
        ("Drink water", ada): 5,
        ("Drink water", bo): 3,
        ("Drink water", kit): 8,
        ("Stretch", ada): 1,
        ("Stretch", kit): 1,
        ("Read 20 minutes", bo): 1,
        ("Take vitamins", bo): 1,
    }
    rng = random.Random(7)
    taps: list[Completion] = []
    for order, (name, icon, owner, schedule, goal, chance, part, hour) in enumerate(habits):
        habit = store.add_habit(
            name,
            owner,
            Rule(start, schedule, goal),
            icon=icon,
            sort_order=order,
            time_of_day=part,
            cue=cues.get(name, ""),
            small_step=small.get(name, ""),
        )
        for person in [owner] if owner else [ada, bo, kit]:
            if reason := why.get((name, person)):
                store.set_reason(habit.id, person, reason)
            for offset in range(HISTORY_DAYS):
                day = start + timedelta(days=offset)
                if isinstance(schedule, Weekdays) and day.weekday() not in schedule.days:
                    continue
                amount = goal.target if rng.random() < chance else goal.target // 2
                if amount:
                    minute = rng.randrange(50)
                    at = datetime.combine(day, time(hour, minute), household.time_zone)
                    key = f"demo-{habit.id}-{person}-{day}"
                    taps.append(Completion(key, habit.id, person, day, at, amount))
            for n in range(now_done.get((name, person), 0)):
                key = f"demo-{habit.id}-{person}-now-{n}"
                taps.append(Completion(key, habit.id, person, today, now))
        if name == "Take vitamins":
            vitamins = habit.id
    for order, (name, icon) in enumerate((("Vitamin D", "☀️"), ("Fish oil", "🐟"))):
        vitamin = store.add_habit(
            name,
            bo,
            Rule(start, Daily(), Checkbox()),
            icon=icon,
            sort_order=len(habits) + order,
            parent_id=vitamins,
        )
        taps += [
            replace(tap, id=f"{tap.id}-{vitamin.id}", habit_id=vitamin.id)
            for tap in taps
            if tap.habit_id == vitamins
        ]
    store.record_all(taps)
