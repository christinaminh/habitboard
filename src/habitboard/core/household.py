"""The household and its people."""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import StrEnum
from zoneinfo import ZoneInfo

from habitboard.core.days import DayClock


@dataclass(frozen=True)
class Household:
    name: str
    time_zone: ZoneInfo
    day_reset: time = time(3)
    locale: str = "en-US"
    week_start: int = 6
    """First day of the week, where Monday is 0."""

    def __post_init__(self) -> None:
        if not 0 <= self.week_start <= 6:
            raise ValueError("the first day of the week must be from 0 (Monday) to 6 (Sunday)")

    @property
    def clock(self) -> DayClock:
        return DayClock(self.time_zone, self.day_reset)


class AvatarKind(StrEnum):
    INITIAL = "initial"
    EMOJI = "emoji"
    IMAGE = "image"


@dataclass(frozen=True)
class Avatar:
    kind: AvatarKind = AvatarKind.INITIAL
    value: str = ""
    """The emoji or image file name. Empty for an initial, which comes from the name."""


@dataclass(frozen=True)
class Person:
    id: int
    name: str
    color: str
    avatar: Avatar = field(default_factory=Avatar)
    sort_order: int = 0
    archived_at: datetime | None = None
    joined_on: date | None = None
    """The first day shared habits apply to them. None means since each habit started."""
