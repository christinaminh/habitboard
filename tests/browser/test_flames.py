import re
from datetime import time, timedelta

import pytest
from playwright.sync_api import Browser, Locator, Page, expect

from habitboard.core.habits import Checkbox, Daily, Rule
from habitboard.core.screens import Night, NightMode
from habitboard.service import BoardService
from tests.browser.conftest import OpenScreen

pytestmark = pytest.mark.browser

BURNING = (
    "getAnimations({subtree: true})"
    ".filter(a => a.animationName === 'flicker' && a.playState === 'running').length"
)


def set_night(service: BoardService, mode: NightMode) -> None:
    screen = next(s for s in service.store.screens() if s.slug == "living-room")
    night = Night(mode, time(0), time(0))
    service.store.update_screen(screen.id, screen.name, None, 60, night)


@pytest.fixture
def streaks(service: BoardService) -> dict[int, int]:
    """Habits for Ada, all open today, by the length of their streak."""
    set_night(service, NightMode.ON)  # These tests may run at any hour.
    today = service.today()
    ids = {}
    for length in (2, 6, 29, 99):
        rule = Rule(today - timedelta(days=length), Daily(), Checkbox())
        habit = service.store.add_habit(f"Streak {length}", 1, rule, sort_order=10 + length)
        for back in range(1, length + 1):
            day = today - timedelta(days=back)
            service.store.set_amount(habit.id, 1, day, 1, service.now())
        ids[length] = habit.id
    return ids


def moving(element: Locator) -> int:
    return int(element.evaluate(f"el => el.{BURNING}"))


def test_flames_grow_with_the_streak_and_then_rest(
    streaks: dict[int, int], url: str, open_screen: OpenScreen
) -> None:
    page = open_screen(f"{url}/screen/living-room#person-1-today")
    rows = page.locator(".streak-row")
    expect(rows.filter(has_text="Streak 2").locator(".flame")).to_have_count(0)
    for length, level in ((6, 1), (29, 2), (99, 3)):
        name = page.locator(".streak-row", has=page.get_by_text(f"Streak {length}", exact=True))
        expect(name.locator(".flame")).to_have_class(re.compile(rf"level-{level}\b"))

    # It starts when it is scrolled into view, and stops by itself.
    last = page.locator(f'[data-flame="streak-{streaks[99]}"]')
    expect(last).not_to_have_class(re.compile("lit"))
    last.scroll_into_view_if_needed()
    expect(last).to_have_class(re.compile("lit"))
    assert moving(last) > 0
    page.wait_for_function(
        f"key => document.querySelector(key).{BURNING} === 0",
        arg=f'[data-flame="streak-{streaks[99]}"]',
        timeout=8000,
    )


def test_finishing_a_habit_sets_its_check_mark_on_fire(
    streaks: dict[int, int], url: str, open_screen: OpenScreen
) -> None:
    page = open_screen(f"{url}/screen/living-room")
    for length, level in ((2, 1), (6, 2), (29, 3), (99, 4)):
        mark = page.locator(f'[data-key="cell-{streaks[length]}-1"]')
        mark.tap()
        expect(mark.locator(f".burn-{level}")).to_be_attached()
        assert moving(mark) > 0
    # Undone at once, there is nothing to celebrate.
    page.get_by_role("button", name="Undo").tap()
    expect(mark.locator(".burn")).to_have_count(0)
    # Without a streak there is no fire.
    page.get_by_role("button", name="Stretch, Ada").tap()
    expect(page.locator(".just-done")).to_have_count(1)
    expect(page.locator(".burn")).to_have_count(0)


def test_todays_square_burns_and_a_corrected_day_does_not(
    streaks: dict[int, int], service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    today = service.today()
    page = open_screen(f"{url}/screen/living-room#person-1")
    page.locator(f'[data-key="day-{streaks[29]}-{today}"]').tap()
    expect(page.locator(f'[data-key="day-{streaks[29]}-{today}"] .burn-3')).to_be_attached()
    expect(page.locator(".burn")).to_have_count(1)

    past = page.locator(f'[data-key="day-{streaks[99]}-{today - timedelta(days=2)}"]')
    past.tap()
    expect(past).to_have_class(re.compile("missed"))
    past.tap()
    expect(past).to_have_class(re.compile(r"\bdone\b"))
    expect(past.locator(".burn")).to_have_count(0)


def quiet(page: Page, habit: int) -> None:
    mark = page.locator(f'[data-key="cell-{habit}-1"]')
    mark.tap()
    expect(mark).to_have_class(re.compile("is-done"))
    fire = mark.locator(".burn")
    assert fire.count() == 0 or fire.evaluate("el => getComputedStyle(el).opacity") == "0"


def test_no_fire_at_night(
    streaks: dict[int, int], service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    set_night(service, NightMode.DIM)
    quiet(open_screen(f"{url}/screen/living-room"), streaks[29])


def test_no_fire_with_reduced_motion(streaks: dict[int, int], url: str, browser: Browser) -> None:
    context = browser.new_context(reduced_motion="reduce", has_touch=True)
    page = context.new_page()
    page.goto(f"{url}/screen/living-room")
    quiet(page, streaks[29])
    context.close()
