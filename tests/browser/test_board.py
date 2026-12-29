import re
from collections.abc import Iterator
from datetime import UTC, datetime, time, timedelta

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from habitboard.core.habits import Checkbox, Completion, Daily, Rule, TimeOfDay
from habitboard.core.screens import Night, NightMode
from habitboard.service import BoardService
from tests.browser.conftest import OpenScreen, drag
from tests.server import running

pytestmark = pytest.mark.browser

DONE = re.compile("is-done")
DONE_DAY = re.compile(r"\bdone\b")


def card(page: Page, name: str) -> Locator:
    return page.locator(".habit", has_text=name)


def cell(page: Page, habit: str, person: str) -> Locator:
    return page.locator(f'.cell[aria-label^="{habit}, {person}:"]')


def tab(page: Page, name: str) -> Locator:
    return page.locator(".tab", has_text=name)


def test_tap_and_undo_appear_on_every_screen(url: str, open_screen: OpenScreen) -> None:
    pages = [open_screen(f"{url}/screen/living-room#person-1-today") for _ in range(3)]
    for page in pages:
        expect(card(page, "Stretch")).to_be_visible()

    card(pages[0], "Stretch").locator(".habit-main").tap()
    for page in pages:
        expect(card(page, "Stretch")).to_have_class(DONE, timeout=1000)

    pages[0].get_by_role("button", name="Undo").tap()
    for page in pages:
        expect(card(page, "Stretch")).not_to_have_class(DONE, timeout=1000)


def test_two_people_counting_at_once(url: str, open_screen: OpenScreen) -> None:
    one, two = (open_screen(f"{url}/screen/living-room#person-1-today") for _ in range(2))

    card(one, "Water").locator(".habit-main").tap()
    card(two, "Water").locator(".habit-main").tap()
    card(one, "Water").locator(".habit-main").tap()

    for page in (one, two):
        expect(card(page, "Water")).to_contain_text("3 of 3 glasses")
        expect(card(page, "Water")).to_have_class(DONE)


def test_everyone_marks_a_shared_habit_themselves(url: str, open_screen: OpenScreen) -> None:
    page, other = (open_screen(f"{url}/screen/living-room") for _ in range(2))

    cell(page, "Read", "Bo").tap()
    for screen in (page, other):
        expect(cell(screen, "Read", "Bo")).to_have_class(DONE)
        expect(cell(screen, "Read", "Ada")).not_to_have_class(DONE)

    cell(other, "Read", "Ada").tap()
    expect(cell(page, "Read", "Ada")).to_have_class(DONE)
    page.wait_for_timeout(450)  # Longer than the double-tap guard
    cell(page, "Read", "Bo").tap()
    for screen in (page, other):
        expect(cell(screen, "Read", "Bo")).not_to_have_class(DONE)
        expect(cell(screen, "Read", "Ada")).to_have_class(DONE)


def test_main_screen_shows_every_task_without_streaks(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")

    expect(page.locator(".cell")).to_have_count(4)  # Two personal, and one shared by two people
    expect(cell(page, "Stretch", "Bo")).to_have_count(0)
    expect(page.get_by_text("streak")).to_have_count(0)

    # A person's page opens on their past days, with today's list beside them.
    tab(page, "Ada").tap()
    expect(page.locator(".week-grid .grid-name")).to_have_count(3)
    expect(page.get_by_role("link", name="Week")).to_have_attribute("aria-current", "page")
    page.get_by_role("link", name="Today").tap()
    expect(page.locator(".streaks .streak-row")).to_have_count(3)


def test_screen_returns_to_its_default_person(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/bedroom")
    expect(tab(page, "Bo")).to_have_attribute("aria-current", "page")

    tab(page, "Everyone").tap()
    expect(tab(page, "Everyone")).to_have_attribute("aria-current", "page")
    expect(tab(page, "Bo")).to_have_attribute("aria-current", "page")
    expect(page.locator(".week-grid")).to_be_visible()


def test_new_device_chooses_a_screen_and_remembers_it(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(url)
    page.get_by_role("button", name="Kitchen", exact=True).tap()
    page.get_by_role("button", name="Ada", exact=True).tap()
    page.get_by_role("button", name="Add this screen").tap()

    expect(page).to_have_url(f"{url}/screen/kitchen")
    expect(tab(page, "Ada")).to_have_attribute("aria-current", "page")
    page.goto(url)
    expect(page).to_have_url(f"{url}/screen/kitchen")


def test_phone_does_not_need_a_screen(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(url)
    page.get_by_role("button", name="None, this is a phone or computer").tap()

    expect(cell(page, "Read", "Ada")).to_be_visible()
    page.reload()
    expect(cell(page, "Read", "Ada")).to_be_visible()


def test_unknown_screen_can_be_added(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/play-room")

    expect(page.get_by_label("Screen name")).to_have_value("Play room")
    page.get_by_role("button", name="Add this screen").tap()

    expect(cell(page, "Read", "Ada")).to_be_visible()


@pytest.fixture
def restartable(service: BoardService) -> Iterator[tuple[str, BoardService]]:
    with running(service) as url:
        pass
    yield url, service


def test_recovers_after_the_server_restarts(
    restartable: tuple[str, BoardService], open_screen: OpenScreen
) -> None:
    url, service = restartable
    port = int(url.rsplit(":", 1)[1])
    with running(service, port):
        page = open_screen(f"{url}/screen/living-room#person-1-today")
        expect(card(page, "Stretch")).to_be_visible()

    expect(page.get_by_text("Not connected since")).to_be_visible(timeout=8000)
    card(page, "Stretch").locator(".habit-main").tap()
    expect(page.get_by_text("That didn't save")).to_be_visible(timeout=10_000)
    expect(card(page, "Stretch")).not_to_have_class(DONE)

    service.complete("elsewhere-1", 1, 1)
    with running(service, port):
        expect(card(page, "Stretch")).to_have_class(DONE, timeout=8000)
        expect(page.get_by_text("Not connected")).to_be_hidden()


def test_accepting_a_suggestion_moves_the_habit_on_every_screen(
    service: BoardService, open_screen: OpenScreen
) -> None:
    today = service.today()
    rule = Rule(today - timedelta(days=9), Daily(), Checkbox())
    vitamins = service.store.add_habit("Vitamins", 1, rule, time_of_day=TimeOfDay.MORNING)
    days = [today - timedelta(days=n) for n in range(1, 8)]
    service.store.record_all(
        Completion(f"vitamins-{day}", vitamins.id, 1, day, datetime.combine(day, time(22), UTC))
        for day in days
    )
    with running(service) as url:
        one, two = (open_screen(f"{url}/screen/living-room") for _ in range(2))
        expect(two.get_by_role("img", name="Morning")).to_be_visible()

        one.get_by_role("button", name="Yes, move it").tap()

        for page in (one, two):
            expect(page.get_by_role("img", name="Night")).to_be_visible()
            expect(page.get_by_role("img", name="Morning")).to_have_count(0)
            expect(page.locator(".suggestion")).to_have_count(0)


def test_correcting_past_days(service: BoardService, url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room#person-1-today")
    page.get_by_role("link", name="Week").tap()
    yesterday = service.today() - timedelta(days=1)

    page.locator(f'[data-key="day-1-{yesterday}"]').tap()
    expect(page.locator(f'[data-key="day-1-{yesterday}"]')).to_have_class(DONE_DAY)

    page.locator(f'[data-key="day-2-{yesterday}"]').tap()
    page.get_by_role("button", name="More").tap()
    page.get_by_role("button", name="Save").tap()
    expect(page.locator(f'[data-key="day-2-{yesterday}"]')).to_have_text("1")

    page.get_by_role("link", name="Stretch").tap()
    expect(page.get_by_text("1 of the last 3 days")).to_be_visible()
    expect(page.locator(".month")).to_be_visible()


def test_past_days_as_a_grid(service: BoardService, url: str, open_screen: OpenScreen) -> None:
    today = service.today()
    store = service.store
    rule = Rule(today - timedelta(days=60), Daily(), Checkbox())
    walk = store.add_habit("Walk", 1, rule, sort_order=9)
    store.add_habit("Slowly", 1, rule, parent_id=walk.id)
    old = today - timedelta(days=16)
    store.set_amount(walk.id, 1, old, 1, service.now())
    page = open_screen(f"{url}/screen/living-room#person-1")

    expect(page.locator(".week-grid .grid-row")).to_have_count(6)
    expect(page.locator(".week-grid .is-part")).to_contain_text("Slowly")
    # Before the habit was added there is nothing to see.
    early = page.locator(f'[data-key="day-1-{today - timedelta(days=5)}"]')
    expect(early).to_be_hidden()

    # A day in the month opens its week.
    page.get_by_role("link", name="Month").tap()
    if old.month != today.month:
        page.get_by_role("button", name="Earlier").tap()
    row = page.get_by_role("button", name="Walk: 1 done")
    expect(row).to_be_visible()
    expect(row.locator(f'[data-day="{old}"]')).to_have_class(DONE_DAY)
    row.locator(f'[data-day="{old}"]').tap()
    expect(page.locator(f'[data-key="day-{walk.id}-{old}"]')).to_have_class(DONE_DAY)
    expect(page.get_by_role("button", name="Later")).to_be_enabled()

    # So does a day before the habit was added, which has no square.
    page.get_by_role("link", name="Month").tap()
    if old.month != today.month:
        page.get_by_role("button", name="Earlier").tap()
    box = page.locator(f'.month-grid button [data-day="{old}"]').first.bounding_box()
    assert box
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(page.locator(f'[data-key="day-{walk.id}-{old}"]')).to_have_class(DONE_DAY)

    # Tapping the person again leads back to this week.
    tab(page, "Ada").tap()
    expect(page.locator(f'[data-key="day-{walk.id}-{today}"]')).to_be_visible()


def test_a_missed_habit_shows_why_it_is_worth_it(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")
    # One line for each person at most on the shared board, and every missed habit on their page.
    expect(page.locator(".board-habit .reason")).to_have_count(2)

    tab(page, "Ada").tap()
    page.get_by_role("link", name="Today").tap()
    expect(page.locator(".habit .reason")).to_have_count(3)
    expect(card(page, "Read").locator(".reason")).to_contain_text("(Social Science & Medicine")

    card(page, "Read").tap()
    expect(card(page, "Read").locator(".reason")).to_have_count(0)


def test_a_reason_stays_on_the_persons_page(url: str, open_screen: OpenScreen) -> None:
    wall = open_screen(f"{url}/screen/living-room")
    page = open_screen(f"{url}/screen/living-room#person-2-today")
    page.get_by_role("button", name="Would it help to write").tap()
    page.get_by_role("textbox", name="Read").fill("To unwind")
    page.get_by_role("button", name="Save").tap()

    expect(card(page, "Read").locator(".reason").first).to_have_text("To unwind")
    expect(page.get_by_role("button", name="Would it help to write")).to_have_count(0)
    expect(page.get_by_role("button", name="Change why")).to_be_visible()
    # Everyone does this habit, so the shared board shows the study instead.
    expect(wall.locator(".board-habit", has_text="Read").locator(".reason")).to_contain_text("read")
    expect(wall.get_by_text("To unwind")).to_have_count(0)


def always_night(service: BoardService, mode: NightMode, idle_seconds: int = 60) -> None:
    screen = next(s for s in service.store.screens() if s.slug == "living-room")
    night = Night(mode, time(0), time(0))
    service.store.update_screen(screen.id, screen.name, None, idle_seconds, night)


def test_a_touch_wakes_a_screen_that_is_off_and_does_nothing_else(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    always_night(service, NightMode.OFF, idle_seconds=2)
    page = open_screen(f"{url}/screen/living-room#person-1-today")
    root = page.locator("html")
    expect(root).to_have_attribute("data-night", "off")
    box = card(page, "Stretch").locator(".habit-main").bounding_box()
    assert box
    x, y = box["x"] + 20, box["y"] + 20

    page.touchscreen.tap(x, y)
    expect(root).to_have_attribute("data-night", "awake")
    expect(card(page, "Stretch")).not_to_have_class(DONE)

    page.touchscreen.tap(x, y)
    expect(card(page, "Stretch")).to_have_class(DONE)
    expect(root).to_have_attribute("data-night", "off", timeout=5000)


def test_a_dimmed_screen_still_takes_taps(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    always_night(service, NightMode.DIM)
    page = open_screen(f"{url}/screen/living-room#person-1-today")
    expect(page.locator("html")).to_have_attribute("data-night", "dim")

    card(page, "Stretch").locator(".habit-main").tap()

    expect(card(page, "Stretch")).to_have_class(DONE)
    expect(page.locator("html")).to_have_attribute("data-night", "awake")


def test_night_hours_can_pass_midnight(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")
    script = """async ([starts_at, ends_at, moment, zone]) => {
        const {isNight} = await import('/static/js/night.js');
        return isNight({starts_at, ends_at}, new Date(moment), zone);
    }"""
    for starts, ends, moment, zone, expected in [
        ("22:00:00", "07:00:00", "21:59", "UTC", False),
        ("22:00:00", "07:00:00", "22:00", "UTC", True),
        ("22:00:00", "07:00:00", "00:30", "UTC", True),
        ("22:00:00", "07:00:00", "07:00", "UTC", False),
        ("22:00:00", "07:00:00", "21:59", "Europe/Berlin", True),
        ("01:00:00", "05:00:00", "00:59", "UTC", False),
        ("01:00:00", "05:00:00", "04:59", "UTC", True),
    ]:
        args = [starts, ends, f"2026-01-15T{moment}:00Z", zone]
        assert page.evaluate(script, args) is expected, args


def rows(page: Page) -> Locator:
    return page.locator(".board-habit")


def names(page: Page) -> Locator:
    return page.locator(".board-habit strong")


def test_dragging_habits_into_another_order(url: str, open_screen: OpenScreen) -> None:
    one, two = (open_screen(f"{url}/screen/living-room") for _ in range(2))
    expect(names(one)).to_have_text(["Stretch", "Water", "Read"])

    drag(one, rows(one).first, rows(one).last, hold=0.5)

    for page in (one, two):
        expect(names(page)).to_have_text(["Water", "Read", "Stretch"])
    one.get_by_role("button", name="Undo").tap()
    for page in (one, two):
        expect(names(page)).to_have_text(["Stretch", "Water", "Read"])


def test_moving_without_holding_only_scrolls(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")

    drag(page, rows(page).first, rows(page).last)

    page.wait_for_timeout(300)
    expect(names(page)).to_have_text(["Stretch", "Water", "Read"])


def test_dragging_on_a_persons_page_marks_nothing(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room#person-1-today")

    drag(page, card(page, "Stretch"), card(page, "Read"), hold=0.5)

    expect(page.locator(".habit strong")).to_have_text(["Water", "Read", "Stretch"])
    expect(page.locator(".habit.is-done")).to_have_count(0)
    # A tap right after letting go counts.
    card(page, "Read").locator(".habit-main").tap()
    expect(card(page, "Read")).to_have_class(DONE)


def test_an_update_does_not_interrupt_dragging(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    page = open_screen(f"{url}/screen/living-room")
    expect(names(page)).to_have_count(3)

    drag(page, rows(page).first, rows(page).last, 0.5, lambda: service.complete("elsewhere", 1, 1))

    expect(names(page)).to_have_text(["Water", "Read", "Stretch"])
    expect(cell(page, "Stretch", "Ada")).to_have_class(DONE)


@pytest.mark.parametrize("is_tap", [True, False])
def test_an_update_does_not_move_what_a_finger_is_on(
    service: BoardService, url: str, open_screen: OpenScreen, is_tap: bool
) -> None:
    page = open_screen(f"{url}/screen/living-room")
    mark = cell(page, "Read", "Ada")
    expect(mark).to_be_visible()
    page.wait_for_timeout(300)
    place = mark.bounding_box()
    assert place
    at = {"x": place["x"] + place["width"] / 2, "y": place["y"] + place["height"] / 2}
    client = page.context.new_cdp_session(page)

    def touch(kind: str, *points: dict[str, float]) -> None:
        client.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": list(points)})

    touch("touchStart", at)
    service.complete("elsewhere", 3, 2)  # Its row gets shorter, which moves the mark.
    page.wait_for_timeout(300)
    assert mark.bounding_box() == place
    if not is_tap:
        touch("touchMove", {"x": 5, "y": 5})
    touch("touchEnd")

    # Letting go shows the update, and a tap does what it was meant to.
    expect(cell(page, "Read", "Bo")).to_have_class(DONE)
    expect(page).to_have_url(f"{url}/screen/living-room")
    page.wait_for_timeout(300)
    assert (mark.get_attribute("aria-pressed") == "true") is is_tap


def test_a_finger_that_is_there_first_does_not_stop_the_page(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    page = open_screen("about:blank")
    waiting: list[Route] = []
    page.route("**/api/v1/events", waiting.append)
    page.goto(f"{url}/screen/living-room")
    expect(page.get_by_text("Loading")).to_be_visible()
    client = page.context.new_cdp_session(page)
    point = {"x": 300, "y": 900}
    client.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [point]})

    waiting[0].continue_()

    expect(page.locator(".board-row").first).to_be_visible()
    client.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
