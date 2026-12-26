"""Habit days: which day a moment counts for, given the household's reset time."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ONE_DAY = timedelta(days=1)
BACKFILL_DAYS = 7


@dataclass(frozen=True)
class DayClock:
    """Maps moments to habit days, which run from one reset time to the next."""

    time_zone: ZoneInfo
    reset: time = time(3)

    def __post_init__(self) -> None:
        if self.reset.tzinfo is not None:
            raise ValueError("the reset time must not have a time zone")

    def start_of(self, day: date) -> datetime:
        """Return the UTC moment when a habit day starts.

        If the clocks go back over the reset time, the day starts the first time it is reached.
        If they skip it, the day starts as if they had not changed yet.
        """
        return datetime.combine(day, self.reset, self.time_zone).astimezone(UTC)

    def day_of(self, moment: datetime) -> date:
        """Return the habit day a moment belongs to."""
        if moment.tzinfo is None:
            raise ValueError("the moment must have a time zone")
        # Compare moments, not wall-clock times: those repeat when the clocks go back.
        day = moment.astimezone(self.time_zone).date()
        while self.start_of(day) > moment:  # Twice if a time zone change skipped a whole date.
            day -= ONE_DAY
        return day


def can_edit(day: date, today: date, *, is_admin: bool = False) -> bool:
    """Whether completions on a day may be added or undone."""
    if day > today:
        return False
    return is_admin or day >= today - BACKFILL_DAYS * ONE_DAY
