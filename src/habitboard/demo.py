"""A made-up household for screenshots, development and trying Habitboard out."""

import random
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
    TimesPerWeek,
    Weekdays,
)
from habitboard.core.household import Avatar, AvatarKind, Household
from habitboard.storage.store import Store

HISTORY_DAYS = 70


def load_demo(store: Store, now: datetime | None = None) -> None:
    """Fill an empty store with people, habits and ten weeks of history."""
    now = now or datetime.now(UTC)
    household = Household("Demo household", ZoneInfo("America/New_York"))
    today = household.clock.day_of(now)
    start = today - timedelta(days=HISTORY_DAYS)
    store.save_household(household)

    ada = store.add_person("Ada", "#0f766e", Avatar(AvatarKind.EMOJI, "🦊"), 1).id
    bo = store.add_person("Bo", "#b4451f", Avatar(), 2).id
    kit = store.add_person("Kit", "#6d3fb0", Avatar(AvatarKind.EMOJI, "🐙"), 3).id

    # Name, icon, owner, schedule, goal, chance of doing it on a day, done so far today
    habits: list[tuple[str, str, int | None, Schedule, Goal, float, int]] = [
        ("Stretch", "🧘", ada, Daily(), Checkbox(), 0.97, 1),
        ("Drink water", "💧", ada, Daily(), Count(8, "glasses"), 0.9, 5),
        ("Read 20 minutes", "📖", ada, Daily(), Checkbox(), 0.85, 0),
        ("Go for a run", "🏃", ada, TimesPerWeek(3, household.week_start), Checkbox(), 0.55, 0),
        ("Take vitamins", "💊", bo, Daily(), Checkbox(), 0.95, 1),
        ("Practice guitar", "🎸", bo, TimesPerWeek(4, household.week_start), Checkbox(), 0.6, 0),
        ("Pack lunch", "🥪", bo, Weekdays(frozenset(range(5))), Checkbox(), 0.8, 0),
        ("No phone in bed", "📵", bo, Daily(), Checkbox(), 0.7, 0),
        ("Feed the fish", "🐟", kit, Daily(), Checkbox(), 0.98, 1),
        ("Homework", "✏️", kit, Weekdays(frozenset(range(5))), Checkbox(), 0.9, 0),
        ("Brush teeth", "🪥", kit, Daily(), Count(2, "times"), 0.95, 1),
        ("Water the plants", "🪴", None, TimesPerWeek(2, household.week_start), Checkbox(), 0.4, 0),
        ("Empty dishwasher", "🍽️", None, Daily(), Checkbox(), 0.9, 1),
        ("Take out recycling", "♻️", None, Weekdays(frozenset({1, 4})), Checkbox(), 0.95, 0),
    ]
    rng = random.Random(7)
    taps: list[Completion] = []
    for order, (name, icon, owner, schedule, goal, chance, so_far) in enumerate(habits):
        habit = store.add_habit(
            name, owner, Rule(start, schedule, goal), icon=icon, sort_order=order
        )
        for offset in range(HISTORY_DAYS):
            day = start + timedelta(days=offset)
            if isinstance(schedule, Weekdays) and day.weekday() not in schedule.days:
                continue
            amount = goal.target if rng.random() < chance else goal.target // 2
            person = owner or rng.choice([ada, ada, bo, kit])
            if amount:
                at = datetime.combine(day, time(18), household.time_zone)
                taps.append(Completion(f"demo-{habit.id}-{day}", habit.id, person, day, at, amount))
        for n in range(so_far):
            taps.append(Completion(f"demo-{habit.id}-now-{n}", habit.id, owner or bo, today, now))
    store.record_all(taps)
