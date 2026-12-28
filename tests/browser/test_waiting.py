from datetime import time
from pathlib import Path
from urllib.parse import quote

import pytest
from playwright.sync_api import Route, expect

from habitboard.auth import hash_password
from habitboard.config import Hosting
from habitboard.core.screens import Night, NightMode
from habitboard.service import BoardService
from tests.browser.conftest import OpenScreen
from tests.server import running

pytestmark = pytest.mark.browser

WAITING = Path(__file__).parents[2] / "helpers/pi/kiosk/waiting.html"


def test_a_kiosk_that_starts_first_waits_for_the_server(
    service: BoardService, open_screen: OpenScreen
) -> None:
    with running(service) as url:
        pass
    address = f"{url}/screen/living-room"
    page = open_screen(f"{WAITING.as_uri()}?url={quote(address, safe='')}")
    expect(page.get_by_text("Waiting for Habitboard")).to_be_visible()

    with running(service, int(url.rsplit(":", 1)[1])):
        expect(page).to_have_url(address, timeout=8000)
        expect(page.locator("#main .board")).to_be_visible()
        page.goto("about:blank")


def test_every_page_recovers_by_itself(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    down = True

    def answer(route: Route) -> None:
        if down:
            route.fulfill(status=502)
        else:
            route.continue_()

    # The files load, but the server is just restarting behind its proxy.
    settings, past = open_screen("about:blank"), open_screen("about:blank")
    settings.route("**/api/v1/**", answer)
    settings.goto(f"{url}/admin#habits/1")
    past.route("**/api/v1/events", answer)
    past.route("**/api/v1/history?**", answer)
    past.goto(f"{url}/screen/living-room#person-1")
    expect(settings.get_by_text("The settings didn't load.")).to_be_visible()
    expect(past.get_by_text("Loading")).to_be_visible()
    past.wait_for_timeout(500)
    down = False

    expect(settings.get_by_label("Name", exact=True)).to_have_value("Stretch", timeout=8000)
    expect(past.locator(".week-grid")).to_be_visible(timeout=8000)


def test_attempts_are_further_and_further_apart(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(url)

    waits = page.evaluate(
        """async () => {
            const {backoff} = await import('/static/js/backoff.js');
            const wait = backoff();
            const waits = Array.from({length: 7}, wait.next);
            wait.reset();
            return [...waits, wait.next()];
        }"""
    )

    assert waits == [2000, 4000, 8000, 16000, 30000, 30000, 30000, 2000]


def test_a_display_that_something_else_looks_after(
    service: BoardService, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password("a long password"))
    [bedroom, _] = service.store.screens()
    service.store.update_screen(
        bedroom.id, bedroom.name, None, 60, Night(NightMode.OFF, time(0), time(0))
    )
    with running(service, hosting=Hosting(manage_displays=False)) as url:
        page = open_screen(f"{url}/screen/bedroom")
        expect(page.locator(".board-row").first).to_be_visible()
        page.wait_for_timeout(1200)  # The board checks the time every second.
        expect(page.locator("html")).to_have_attribute("data-night", "")

        page.goto(f"{url}/admin#screens/{bedroom.id}")
        page.get_by_label("Admin password").or_(page.locator("[type=password]")).fill(
            "a long password"
        )
        page.get_by_role("button", name="Log in").tap()
        expect(page.get_by_label("Name", exact=True)).to_have_value("Bedroom")
        expect(page.get_by_text("At night")).to_have_count(0)
        page.get_by_label("Name", exact=True).fill("Guest room")
        page.get_by_role("button", name="Save").tap()
        expect(page.get_by_text("Guest room").first).to_be_visible()
        page.goto("about:blank")

    assert service.store.screens()[0].night.mode == NightMode.OFF


def test_a_device_keeps_what_it_remembered_under_older_names(
    url: str, open_screen: OpenScreen
) -> None:
    page = open_screen(f"{url}/screen/living-room")
    page.evaluate("localStorage.clear(); localStorage.setItem('habitboard-screen', 'bedroom')")

    page.goto(url)

    expect(page).to_have_url(f"{url}/screen/bedroom")
    assert page.evaluate("Object.entries(localStorage)") == [["habits.screen", "bedroom"]]
