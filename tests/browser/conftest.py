import os
from collections.abc import Callable, Iterator
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import Browser, Error, Locator, Page, expect, sync_playwright

from habitboard.core.habits import Checkbox, Count, Daily, Rule
from habitboard.core.household import Household
from habitboard.service import BoardService
from habitboard.storage.store import Store
from tests.server import running

expect.set_options(timeout=3000)

OpenScreen = Callable[..., Page]


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    # An installed browser, so there is nothing to download. Set to "msedge" to use Edge.
    channel = os.environ.get("HABITBOARD_TEST_BROWSER", "chrome")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel)
        yield browser
        browser.close()


@pytest.fixture
def service(store: Store) -> BoardService:
    household = Household("Demo", ZoneInfo("UTC"))
    store.save_household(household)
    ada, bo = store.add_person("Ada", "#0f766e"), store.add_person("Bo", "#b4451f")
    start = household.clock.day_of(datetime.now(UTC)) - timedelta(days=3)
    store.add_habit("Stretch", ada.id, Rule(start, Daily(), Checkbox()))
    store.add_habit("Water", ada.id, Rule(start, Daily(), Count(3, "glasses")), sort_order=1)
    store.add_habit("Read", None, Rule(start, Daily(), Checkbox()), sort_order=2)
    store.add_screen("Living room")
    store.add_screen("Bedroom", bo.id, idle_seconds=1)
    return BoardService(store)


@pytest.fixture
def empty(store: Store) -> BoardService:
    """A new install, before setup."""
    return BoardService(store)


@pytest.fixture
def url(service: BoardService) -> Iterator[str]:
    with running(service) as url:
        yield url


@pytest.fixture
def open_screen(browser: Browser) -> Iterator[OpenScreen]:
    """Open a page as a separate device, failing the test on any script error."""
    contexts = []
    errors: list[str] = []

    def open_page(address: str) -> Page:
        context = browser.new_context(viewport={"width": 720, "height": 1280}, has_touch=True)
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(address)
        return page

    yield open_page
    for context in contexts:
        for frame in (frame for page in context.pages for frame in page.frames):
            # Pytest shows this only if the test failed.
            with suppress(Error):
                text = frame.evaluate("document.body.innerText")
                print(f"--- {frame.url}\n{text[:800]}")
        context.close()
    assert errors == []


def swipe(page: Page, item: Locator, by: float = -150, start: float = 0.95) -> None:
    """Slide a finger sideways, from a share of the item's width."""
    expect(item).to_be_visible()
    page.wait_for_timeout(100)  # The page may be drawn again just after it appears.
    box = item.bounding_box()
    assert box
    x, y = box["x"] + box["width"] * start, box["y"] + box["height"] / 2
    client = page.context.new_cdp_session(page)
    for step in range(11):
        client.send(
            "Input.dispatchTouchEvent",
            {
                "type": "touchMove" if step else "touchStart",
                "touchPoints": [{"x": x + by * step / 10, "y": y + step / 2}],
            },
        )
        page.wait_for_timeout(15)
    client.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(300)  # Chromium ignores a tap within 0.1 s, faster than any finger.


def edit(page: Page, name: str) -> None:
    """Open a habit's editor from its row."""
    swipe(page, page.locator(".board-habit", has_text=name))
    page.get_by_role("button", name=f"Edit {name}").tap()


def drag(
    page: Page,
    item: Locator,
    target: Locator,
    hold: float = 0,
    meanwhile: Callable[[], object] = lambda: None,
    share: float | None = None,
) -> None:
    """Drag with a real touch, so the browser may decide to scroll instead.

    It ends just past the target, or at a share of its height: 0.5 is right on it.
    """
    boxes = item.bounding_box(), target.bounding_box()
    if not all(boxes):  # The page was just drawn again.
        page.wait_for_timeout(300)
        boxes = item.bounding_box(), target.bounding_box()
    assert boxes[0] and boxes[1]
    x = boxes[0]["x"] + min(40, boxes[0]["width"] / 2)
    start, end = (box["y"] + box["height"] / 2 for box in boxes if box)
    if share is not None:
        end = boxes[1]["y"] + boxes[1]["height"] * share
    elif start != end:
        end = boxes[1]["y"] + boxes[1]["height"] * (0.95 if end > start else 0.05)
    client = page.context.new_cdp_session(page)

    def touch(kind: str, *points: dict[str, float]) -> None:
        client.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": list(points)})

    touch("touchStart", {"x": x, "y": start})
    page.wait_for_timeout(hold * 1000)
    if start != end:
        for step in range(1, 11):
            touch("touchMove", {"x": x, "y": start + (end - start) * step / 10})
            page.wait_for_timeout(20)
            if step == 5 and share is None:
                meanwhile()
        page.wait_for_timeout(100)
        if share is not None:
            meanwhile()
    touch("touchEnd")
