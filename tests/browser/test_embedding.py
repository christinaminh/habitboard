import re
from collections.abc import Iterator
from datetime import time
from typing import Any

import pytest
from playwright.sync_api import FrameLocator, Page, expect

from habitboard.auth import hash_password
from habitboard.core.screens import Night, NightMode
from habitboard.service import BoardService
from tests.browser.conftest import OpenScreen, swipe
from tests.proxy import home_screen

pytestmark = pytest.mark.browser

PASSWORD = "a long password"
ALWAYS = time(0), time(0)


@pytest.fixture
def home(url: str) -> Iterator[str]:
    with home_screen(url) as address:
        yield address


def board(page: Page) -> FrameLocator:
    return page.frame_locator("#app")


def said(page: Page, kind: str) -> list[dict[str, Any]]:
    """What the board told the home screen, oldest first."""
    messages: list[dict[str, Any]] = page.evaluate(
        "kind => received.filter(m => m.type === kind).map(m => m.payload)", kind
    )
    return messages


def wait_for(page: Page, kind: str, payload: dict[str, Any]) -> None:
    page.wait_for_function(
        """([kind, payload]) => {
            const last = received.filter(m => m.type === kind).at(-1)?.payload;
            return last && Object.entries(payload).every(([key, value]) => last[key] === value);
        }""",
        arg=[kind, payload],
    )


def always_night(service: BoardService, mode: NightMode) -> None:
    for screen in service.store.screens():
        service.store.update_screen(
            screen.id, screen.name, screen.default_person_id, 60, Night(mode, *ALWAYS)
        )
    service.changed()


def test_marking_habits_inside_a_home_screen(
    service: BoardService, home: str, open_screen: OpenScreen
) -> None:
    page = open_screen(f"{home}/?screen=bedroom")
    app = board(page)
    cell = app.locator('.cell[aria-label^="Read, Bo:"]')

    # The home screen says which screen this is, and this one usually shows Bo.
    expect(app.locator('.tab[aria-current="page"] .tab-name')).to_have_text("Bo")
    app.get_by_role("button", name="Everyone").tap()
    expect(app.locator("[data-key=change-screen]")).to_have_count(0)
    wait_for(page, "app:badge", {"count": 4, "label": "4 habits left today"})
    expect(page.locator("#badge")).to_have_text("4 habits left today")

    cell.tap()
    expect(cell).to_have_class(re.compile("is-done"))
    wait_for(page, "app:badge", {"count": 3})
    service.complete("elsewhere", 1, 1)  # Live updates pass through the proxy.
    wait_for(page, "app:badge", {"count": 2})

    [ready] = said(page, "app:ready")
    assert ready["id"] == "habits" and ready["version"]
    assert said(page, "app:activity")


def test_the_home_screen_decides_about_night_and_themes(
    service: BoardService, home: str, open_screen: OpenScreen
) -> None:
    always_night(service, NightMode.OFF)
    page = open_screen(home)
    root = board(page).locator("html")
    background = "getComputedStyle(document.body).backgroundColor"

    def color() -> str:
        value: str = root.evaluate(f"() => {background}")
        return value

    # The screen's own night would be black now.
    expect(root).to_have_attribute("data-home-theme", "light")
    expect(root).to_have_attribute("data-night", "")
    expect(root.locator("#night")).to_have_css("opacity", "0")
    page.wait_for_timeout(1200)  # The board checks the time every second.
    expect(root).to_have_attribute("data-night", "")
    assert color() == "rgb(241, 237, 230)"  # From the home screen's /shared/theme.css

    page.locator("#theme").tap()
    expect(root).to_have_attribute("data-home-theme", "dark")
    assert color() == "rgb(25, 22, 19)"

    page.locator("#night").tap()
    expect(root).to_have_attribute("data-home-theme", "night")
    assert color() == "rgb(7, 5, 4)"
    # A reload at night stays dark before the home screen answers again.
    page.evaluate("app.contentWindow.location.reload()")
    expect(board(page).locator(".board-row").first).to_be_visible()
    expect(root).to_have_attribute("data-home-theme", "night")
    page.locator("#night").tap()
    expect(root).to_have_attribute("data-home-theme", "dark")


def test_a_silent_home_screen(service: BoardService, home: str, open_screen: OpenScreen) -> None:
    always_night(service, NightMode.OFF)

    # Promised a home screen, the board waits for it and never turns black by itself.
    waiting = open_screen(f"{home}/?silent")
    waiting.wait_for_function("received.filter(m => m.type === 'app:ready').length > 1")
    expect(board(waiting).locator("#night")).to_have_css("opacity", "0")

    # In any other frame it is a board of its own, with its own settings.
    alone = open_screen(f"{home}/?silent&plain")
    expect(board(alone).locator("html")).to_have_attribute("data-night", "off")
    assert len(said(alone, "app:ready")) == 1

    # A home screen that answers is followed, even if the address does not mention one.
    followed = open_screen(f"{home}/?plain")
    expect(board(followed).locator("html")).to_have_attribute("data-home-theme", "light")
    expect(board(followed).locator("html")).to_have_attribute("data-night", "")


def test_editing_keeps_the_home_screen_waiting(
    service: BoardService, home: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(f"{home}/?screen=living-room&keyboard=on")
    app = board(page)
    wait_for(page, "app:busy", {"busy": False})

    swipe(page, app.locator(".board-habit", has_text="Read"))
    app.get_by_role("button", name="Edit Read").tap()
    name = app.get_by_label("Name", exact=True)
    expect(name).to_have_value("Read")
    # The study is named without a link, which would lead out of the home screen.
    expect(app.get_by_text("Social Science & Medicine")).to_be_visible()
    expect(app.locator("form a")).to_have_count(0)
    assert page.evaluate("app.contentWindow.document.querySelectorAll('[target]').length") == 0

    # The home screen says that this display needs a keyboard.
    name.tap()
    app.locator("#keyboard").get_by_role("button", name="s", exact=True).tap()
    wait_for(page, "app:busy", {"busy": True})
    expect(page.locator("#busy")).to_be_visible()
    app.get_by_role("button", name="Save").tap()

    expect(app.locator(".board-name", has_text="Reads")).to_be_visible()
    wait_for(page, "app:busy", {"busy": False})
    # It is still the same screen inside the same home screen.
    where = page.evaluate("app.contentWindow.location.pathname + app.contentWindow.location.search")
    assert where == "/habits/?embedded=1&screen=living-room"
    assert page.url.startswith(home)

    # The settings work under the prefix too, and keep their login to themselves.
    app.get_by_role("link", name="Settings").tap()
    app.locator('input[type="password"]').fill(PASSWORD)
    app.get_by_role("button", name="Log in").tap()
    app.get_by_role("link", name="Screens").tap()
    expect(app.locator(".item", has_text="Bedroom")).to_be_visible()
    [cookie] = page.context.cookies()
    assert cookie["path"] == "/habits/"
    app.get_by_role("link", name="Board").tap()
    expect(app.locator(".board-row").first).to_be_visible()


def test_a_hidden_board_rests_and_then_catches_up(
    service: BoardService, home: str, open_screen: OpenScreen
) -> None:
    page = open_screen(home)
    cell = board(page).locator('.cell[aria-label^="Read, Bo:"]')
    expect(cell).to_have_attribute("aria-pressed", "false")

    page.locator("#hide").tap()
    expect(board(page).locator("html")).to_have_attribute("data-away", "")
    service.complete("elsewhere", 3, 2)
    wait_for(page, "app:badge", {"count": 3})  # The number on the tile stays right.
    expect(cell).to_have_attribute("aria-pressed", "false")

    page.locator("#hide").tap()
    expect(cell).to_have_attribute("aria-pressed", "true")


def test_messages_from_elsewhere_are_ignored(home: str, open_screen: OpenScreen) -> None:
    page = open_screen(home)
    root = board(page).locator("html")
    expect(root).to_have_attribute("data-home-theme", "light")

    night = {
        "protocol": "home-display",
        "version": 1,
        "type": "shell:night",
        "payload": {"active": True},
    }
    # Only the page around the board counts, not the board itself.
    page.frames[1].evaluate("night => postMessage(night, '*')", night)
    for strange in (
        None,
        "text",
        {**night, "protocol": "other"},
        {**night, "version": 2},
        {**night, "type": "shell:future"},
        {**night, "type": "constructor"},
        {**night, "type": "shell:theme", "payload": {"theme": "pink"}},
        {**night, "payload": None},
    ):
        page.evaluate("message => app.contentWindow.postMessage(message, '*')", strange)
    page.wait_for_timeout(200)
    expect(root).to_have_attribute("data-home-theme", "light")


@pytest.mark.parametrize("size", [(720, 1280), (1280, 720)])
@pytest.mark.parametrize("path", ["#everyone", "#person-1-today", "#person-1", "#person-1-month"])
def test_everything_fits_beside_the_home_screens_bar(
    home: str, open_screen: OpenScreen, size: tuple[int, int], path: str
) -> None:
    page = open_screen("about:blank")
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.goto(home)
    expect(board(page).locator(".board-row").first).to_be_visible()
    page.evaluate("path => { app.contentWindow.location.hash = path; }", path)
    page.wait_for_timeout(300)

    found = page.frames[1].evaluate(
        """() => {
            const shown = {opacityProperty: true, visibilityProperty: true};
            const seen = [...document.querySelectorAll('body *')]
              .filter(e => e.offsetParent && e.checkVisibility(shown));
            const size = e => {
              const {width, height} = e.getBoundingClientRect();
              return [Math.round(width), Math.round(height)];
            };
            const letters = e => parseFloat(getComputedStyle(e).fontSize);
            const hasText = e => [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim());
            const name = e => `${e.className}: ${e.ariaLabel ?? e.textContent.trim()}`.slice(0, 60);
            const main = document.querySelector('#main');
            return {
              small: seen.filter(e => e.matches('button, a, input') && Math.min(...size(e)) < 48)
                .map(e => [name(e), ...size(e)]),
              tiny: seen.filter(e => hasText(e) && letters(e) < 18).map(e => [name(e), letters(e)]),
              wide: main.scrollWidth > main.clientWidth
                || document.documentElement.scrollWidth > innerWidth,
            };
        }"""
    )
    assert found == {"small": [], "tiny": [], "wide": False}
