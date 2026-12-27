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

    # Name, icon, owner (None is shared), schedule, goal, chance of doing it on a day
    weekly = household.week_start
    habits: list[tuple[str, str, int | None, Schedule, Goal, float]] = [
        ("Drink water", "💧", None, Daily(), Count(8, "glasses"), 0.9),
        ("Stretch", "🧘", None, Daily(), Checkbox(), 0.95),
        ("Read 20 minutes", "📖", None, Daily(), Checkbox(), 0.85),
        ("Exercise", "🏃", None, TimesPerWeek(3, weekly), Checkbox(), 0.55),
        ("Practice Spanish", "💬", ada, Daily(), Checkbox(), 0.9),
        ("Journal", "📓", ada, TimesPerWeek(4, weekly), Checkbox(), 0.65),
        ("Take vitamins", "💊", bo, Daily(), Checkbox(), 0.95),
        ("Practice guitar", "🎸", bo, TimesPerWeek(4, weekly), Checkbox(), 0.6),
        ("Homework", "✏️", kit, Weekdays(frozenset(range(5))), Checkbox(), 0.9),
        ("Lights out by 9", "🌙", kit, Daily(), Checkbox(), 0.8),
    ]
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
    for order, (name, icon, owner, schedule, goal, chance) in enumerate(habits):
        habit = store.add_habit(
            name, owner, Rule(start, schedule, goal), icon=icon, sort_order=order
        )
        for person in [owner] if owner else [ada, bo, kit]:
            for offset in range(HISTORY_DAYS):
                day = start + timedelta(days=offset)
                if isinstance(schedule, Weekdays) and day.weekday() not in schedule.days:
                    continue
                amount = goal.target if rng.random() < chance else goal.target // 2
                if amount:
                    at = datetime.combine(day, time(18), household.time_zone)
                    key = f"demo-{habit.id}-{person}-{day}"
                    taps.append(Completion(key, habit.id, person, day, at, amount))
            for n in range(now_done.get((name, person), 0)):
                key = f"demo-{habit.id}-{person}-now-{n}"
                taps.append(Completion(key, habit.id, person, today, now))
    store.record_all(taps)
