from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from habitboard.core.days import DayClock, can_edit


def clock(zone: str, reset: time = time(3)) -> DayClock:
    return DayClock(ZoneInfo(zone), reset)


@pytest.mark.parametrize(
    "zone",
    [
        "America/New_York",
        "Europe/Berlin",
        "Asia/Kolkata",
        "Pacific/Auckland",
        "Australia/Lord_Howe",
    ],
)
def test_reset_time_splits_the_days(zone: str) -> None:
    tz = ZoneInfo(zone)

    assert clock(zone).day_of(datetime(2026, 5, 10, 2, 59, 59, tzinfo=tz)) == date(2026, 5, 9)
    assert clock(zone).day_of(datetime(2026, 5, 10, 3, 0, tzinfo=tz)) == date(2026, 5, 10)
    assert clock(zone).day_of(datetime(2026, 5, 10, 23, 59, tzinfo=tz)) == date(2026, 5, 10)


def test_one_moment_can_be_different_days_in_different_places() -> None:
    moment = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    assert clock("Pacific/Kiritimati", time(0)).day_of(moment) == date(2026, 1, 2)
    assert clock("Pacific/Honolulu").day_of(moment) == date(2025, 12, 31)


def test_day_length_follows_clock_changes() -> None:
    new_york = clock("America/New_York")

    def length(day: date) -> timedelta:
        return new_york.start_of(day + timedelta(days=1)) - new_york.start_of(day)

    assert length(date(2026, 3, 7)) == timedelta(hours=23)
    assert length(date(2026, 10, 31)) == timedelta(hours=25)
    assert length(date(2026, 6, 1)) == timedelta(hours=24)


def test_day_does_not_go_back_when_the_reset_time_repeats() -> None:
    new_york = clock("America/New_York", time(1, 30))
    first = datetime(2026, 11, 1, 1, 30, tzinfo=ZoneInfo("America/New_York"))
    repeated_hour = first.replace(minute=10, fold=1)

    assert new_york.day_of(first) == date(2026, 11, 1)
    assert new_york.day_of(repeated_hour) == date(2026, 11, 1)


def test_reset_time_skipped_by_the_clocks() -> None:
    new_york = clock("America/New_York", time(2, 30))

    assert new_york.start_of(date(2026, 3, 8)) == datetime(2026, 3, 8, 7, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("zone", "around"),
    [
        ("America/New_York", datetime(2026, 3, 8, tzinfo=UTC)),
        ("America/New_York", datetime(2026, 11, 1, tzinfo=UTC)),
        ("Europe/London", datetime(2026, 10, 25, tzinfo=UTC)),
        ("Australia/Lord_Howe", datetime(2026, 4, 4, tzinfo=UTC)),
        ("America/Havana", datetime(2026, 11, 1, tzinfo=UTC)),
        ("America/Santiago", datetime(2026, 4, 5, tzinfo=UTC)),
        ("Pacific/Apia", datetime(2011, 12, 30, tzinfo=UTC)),
    ],
)
@pytest.mark.parametrize("reset", [time(0), time(1, 30), time(2, 30), time(3), time(23, 45)])
def test_days_never_go_backwards_and_contain_their_moments(
    zone: str, around: datetime, reset: time
) -> None:
    day_clock = clock(zone, reset)
    moments = [around + timedelta(minutes=15 * n) for n in range(-200, 200)]
    days = [day_clock.day_of(moment) for moment in moments]

    assert days == sorted(days)
    for moment, day in zip(moments, days, strict=True):
        assert day_clock.start_of(day) <= moment < day_clock.start_of(day + timedelta(days=1))


def test_rejects_ambiguous_input() -> None:
    with pytest.raises(ValueError, match="time zone"):
        clock("UTC").day_of(datetime(2026, 1, 1))  # noqa: DTZ001
    with pytest.raises(ValueError, match="time zone"):
        DayClock(ZoneInfo("UTC"), time(3, tzinfo=UTC))


def test_who_can_edit_which_days() -> None:
    today = date(2026, 5, 10)

    assert can_edit(today, today)
    assert can_edit(date(2026, 5, 3), today)
    assert not can_edit(date(2026, 5, 2), today)
    assert can_edit(date(2026, 5, 2), today, is_admin=True)
    assert not can_edit(date(2026, 5, 11), today, is_admin=True)
