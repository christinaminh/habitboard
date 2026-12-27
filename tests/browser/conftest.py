import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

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
    store.save_household(Household("Demo", ZoneInfo("UTC")))
    ada, bo = store.add_person("Ada", "#0f766e"), store.add_person("Bo", "#b4451f")
    start = datetime.now(UTC).date() - timedelta(days=3)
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
        context.close()
    assert errors == []
