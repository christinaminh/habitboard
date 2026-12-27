"""Converts domain values to and from their stored form. The JSON export will share it."""

import json
from datetime import UTC, datetime
from typing import Any

from habitboard.core.habits import (
    Checkbox,
    Count,
    Daily,
    Goal,
    Paused,
    Schedule,
    TimesPerWeek,
    Weekdays,
)


def schedule_to_json(schedule: Schedule) -> str:
    match schedule:
        case Daily():
            data: dict[str, Any] = {"kind": "daily"}
        case Weekdays(days):
            data = {"kind": "weekdays", "days": sorted(days)}
        case TimesPerWeek(times, week_start):
            data = {"kind": "times_per_week", "times": times, "week_start": week_start}
        case Paused():
            data = {"kind": "paused"}
    return json.dumps(data)


def schedule_from_json(text: str) -> Schedule:
    data = json.loads(text)
    match data["kind"]:
        case "daily":
            return Daily()
        case "weekdays":
            return Weekdays(frozenset(data["days"]))
        case "times_per_week":
            return TimesPerWeek(data["times"], data["week_start"])
        case "paused":
            return Paused()
        case kind:
            raise ValueError(f"unknown schedule kind: {kind}")


def goal_to_json(goal: Goal) -> str:
    match goal:
        case Checkbox():
            data: dict[str, Any] = {"kind": "checkbox"}
        case Count(target, unit):
            data = {"kind": "count", "target": target, "unit": unit}
    return json.dumps(data)


def goal_from_json(text: str) -> Goal:
    data = json.loads(text)
    match data["kind"]:
        case "checkbox":
            return Checkbox()
        case "count":
            return Count(data["target"], data["unit"])
        case kind:
            raise ValueError(f"unknown goal kind: {kind}")


def moment_to_text(moment: datetime) -> str:
    """Format a moment as UTC, in a form that also sorts correctly as text."""
    if moment.tzinfo is None:
        raise ValueError("the moment must have a time zone")
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def moment_from_text(text: str) -> datetime:
    return datetime.fromisoformat(text)
