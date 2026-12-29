import re
from collections.abc import Iterator
from datetime import time
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import FrameLocator, Page, Request, expect

from habitboard.auth import hash_password
from habitboard.config import Hosting
from habitboard.core.habits import Checkbox, Daily, Rule
from habitboard.core.screens import Night, NightMode
from habitboard.service import BoardService, Move
from tests.browser.conftest import OpenScreen, swipe
from tests.proxy import home_screen
from tests.server import running

pytestmark = pytest.mark.browser

PASSWORD = "a long password"
ALWAYS = time(0), time(0)


@pytest.fixture
def server(service: BoardService) -> Iterator[str]:
    with running(service, hosting=Hosting(keyboard_screens=frozenset({"living-room"}))) as url:
        yield url


@pytest.fixture
def home(server: str) -> Iterator[str]:
    with home_screen(server) as address:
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

    def color() -> str:
        value: str = root.evaluate("() => getComputedStyle(document.body).backgroundColor")
        return value

    # The screen's own night would be black now.
    expect(root).to_have_attribute("data-home-theme", "light")
    page.wait_for_timeout(1200)  # The board checks the time every second.
    assert root.get_attribute("data-night") is None
    expect(root.locator("#night")).to_have_css("opacity", "0")
    assert color() == "rgb(241, 237, 230)"  # From the home screen's /shared/theme.css

    page.locator("#theme").tap()
    expect(root).to_have_attribute("data-home-theme", "dark")
    assert color() == "rgb(25, 22, 19)"

    page.locator("#night").tap()
    expect(root).to_have_attribute("data-home-theme", "night")
    assert color() == "rgb(7, 5, 4)"
    assert "theme=night" in page.frames[1].url


def test_pages_start_in_the_theme_they_were_opened_with(home: str, open_screen: OpenScreen) -> None:
    page = open_screen("about:blank")
    # Without any script, this is what the first paint looks like.
    page.route("**/*.js", lambda route: route.abort())
    for path in ("", "admin"):
        page.goto(f"{home}/habits/{path}?embedded=1&screen=bedroom&theme=night")
        assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(7, 5, 4)"
    page.goto(f"{home}/habits/?theme=night")  # A board of its own asks for nothing.
    assert page.locator("#home-theme").count() == 0
    assert page.locator("html").get_attribute("data-home-theme") is None


def test_waiting_for_the_home_screen(
    service: BoardService, home: str, open_screen: OpenScreen
) -> None:
    always_night(service, NightMode.OFF)

    page = open_screen(f"{home}/?silent&night&screen=bedroom")

    # Until it answers, the board says that it is ready every second and goes by its address.
    page.wait_for_function("received.filter(m => m.type === 'app:ready').length > 2")
    expect(board(page).locator("html")).to_have_attribute("data-home-theme", "night")
    expect(board(page).locator("#night")).to_have_css("opacity", "0")
    expect(board(page).locator('.tab[aria-current="page"] .tab-name')).to_have_text("Bo")
    board(page).get_by_role("button", name="Everyone").tap()
    expect(board(page).locator(".board-row").first).to_be_visible()
    page.wait_for_function("received.some(m => m.type === 'app:activity')")
    assert not said(page, "app:busy")


def test_activity_is_only_what_people_do(home: str, open_screen: OpenScreen) -> None:
    page = open_screen(home)
    wait_for(page, "app:busy", {"busy": False})
    page.frames[1].evaluate(
        "for (const kind of ['pointerdown', 'keydown']) dispatchEvent(new Event(kind))"
    )
    page.wait_for_timeout(200)
    assert not said(page, "app:activity")

    for name in ("Bo", "Everyone", "Ada"):
        board(page).get_by_role("button", name=name, exact=True).tap()
    page.wait_for_function("received.some(m => m.type === 'app:activity')")
    page.wait_for_timeout(200)
    assert len(said(page, "app:activity")) == 1  # At most once every 10 seconds


def test_editing_keeps_the_home_screen_waiting(
    service: BoardService, home: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(home)
    app = board(page)
    wait_for(page, "app:busy", {"busy": False})

    swipe(page, app.locator(".board-habit", has_text="Read"))
    app.get_by_role("button", name="Edit Read").tap()
    name = app.get_by_label("Name", exact=True)
    expect(name).to_have_value("Read")
    # The editor knows where it is, and it follows the home screen as well.
    page.locator("#theme").tap()
    expect(app.locator("html")).to_have_attribute("data-home-theme", "dark")
    assert "/admin?" in page.frames[1].url
    for part in ("embedded=1", "screen=living-room", "theme=dark"):
        assert part in page.frames[1].url
    # The study is named without a link, which would lead out of the home screen.
    expect(app.get_by_text("Social Science & Medicine")).to_be_visible()
    expect(app.locator("form a")).to_have_count(0)
    assert page.evaluate("app.contentWindow.document.querySelectorAll('[target]').length") == 0

    # The settings say that this display needs a keyboard.
    name.tap()
    app.locator("#keyboard").get_by_role("button", name="s", exact=True).tap()
    wait_for(page, "app:busy", {"busy": True})
    expect(page.locator("#busy")).to_be_visible()
    app.get_by_role("button", name="Save").tap()

    expect(app.locator(".board-name", has_text="Reads")).to_be_visible()
    wait_for(page, "app:busy", {"busy": False})
    # It is still the same screen inside the same home screen.
    where = page.evaluate("app.contentWindow.location.pathname + app.contentWindow.location.search")
    assert where == "/habits/?embedded=1&screen=living-room&theme=dark"
    assert page.url.startswith(home)

    # The settings work under the prefix too, and keep their login to themselves.
    app.get_by_role("link", name="Settings").tap()
    app.locator('input[type="password"]').fill(PASSWORD)
    app.get_by_role("button", name="Log in").tap()
    app.get_by_role("link", name="Screens").tap()
    expect(app.locator(".item", has_text="Bedroom")).to_be_visible()
    [cookie] = page.context.cookies()
    assert cookie["path"] == "/habits/" and cookie["name"].startswith("habits.")
    names = page.frames[1].evaluate(
        "[...Object.keys(localStorage), ...Object.keys(sessionStorage)]"
    )
    assert all(name.startswith("habits.") for name in names)
    app.get_by_role("link", name="Board").tap()
    expect(app.locator(".board-row").first).to_be_visible()


def test_a_hidden_board_rests_and_then_catches_up(
    service: BoardService, home: str, open_screen: OpenScreen
) -> None:
    page = open_screen("about:blank")
    streams = {"open": 0, "opened": 0}

    def opened(request: Request) -> None:
        if request.url.endswith("/events"):
            streams["open"] += 1
            streams["opened"] += 1

    def closed(request: Request) -> None:
        streams["open"] -= request.url.endswith("/events")

    page.on("request", opened)
    page.on("requestfailed", closed)
    page.on("requestfinished", closed)
    page.goto(home)
    cell = board(page).locator('.cell[aria-label^="Read, Bo:"]')
    expect(cell).to_have_attribute("aria-pressed", "false")
    assert streams == {"open": 1, "opened": 1}

    page.locator("#hide").tap()
    expect(board(page).locator("html")).to_have_attribute("data-away", "")
    service.complete("elsewhere", 3, 2)
    page.wait_for_timeout(300)
    assert streams == {"open": 0, "opened": 1}
    expect(cell).to_have_attribute("aria-pressed", "false")

    page.locator("#hide").tap()
    expect(cell).to_have_attribute("aria-pressed", "true")
    assert streams == {"open": 1, "opened": 2}
    wait_for(page, "app:badge", {"count": 3})


def test_messages_from_elsewhere_are_ignored(home: str, open_screen: OpenScreen) -> None:
    page = open_screen(home)
    root = board(page).locator("html")
    expect(root).to_have_attribute("data-home-theme", "light")

    night = {
        "protocol": "home-display",
        "version": 1,
        "type": "shell:theme",
        "payload": {"theme": "night"},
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
        {**night, "payload": {"theme": "pink"}},
        {**night, "type": "shell:night", "payload": {"active": True}},
        {**night, "payload": None},
    ):
        page.evaluate("message => app.contentWindow.postMessage(message, '*')", strange)
    page.wait_for_timeout(200)
    expect(root).to_have_attribute("data-home-theme", "light")


CHECK = (Path(__file__).parent / "readable.js").read_text("utf-8")
NOTHING = {"small": [], "tiny": [], "faint": [], "wide": False}
DISPLAYS = [(720, 1280), (1280, 720)]


def at_size(open_screen: OpenScreen, address: str, size: tuple[int, int]) -> Page:
    page = open_screen("about:blank")
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.goto(address)
    expect(board(page).locator(".board-row").first).to_be_visible()
    return page


@pytest.mark.parametrize("theme", ["light", "dark", "night"])
@pytest.mark.parametrize("size", DISPLAYS)
def test_everything_can_be_read_and_touched_on_a_display(
    service: BoardService, home: str, open_screen: OpenScreen, size: tuple[int, int], theme: str
) -> None:
    service.complete("a-done-habit", 1, 1)
    service.complete("a-shared-habit", 3, 1)
    rule = Rule(service.today(), Daily(), Checkbox())
    part = service.store.add_habit("Magnesium", 1, rule, icon="*", sort_order=10)
    service.order_habits([], Move(part.id, 1))
    page = at_size(open_screen, f"{home}/{'?night' if theme == 'night' else ''}", size)
    if theme == "dark":
        page.locator("#theme").tap()
    expect(board(page).locator("html")).to_have_attribute("data-home-theme", theme)
    assert page.frames[1].evaluate("parseFloat(getComputedStyle(document.body).fontSize)") >= 24

    for path in ("everyone", "person-1-today", "person-1", "person-1-month", "person-1-3"):
        page.evaluate("path => { app.contentWindow.location.hash = path; }", path)
        page.wait_for_timeout(300)
        assert page.frames[1].evaluate(CHECK, [64, 22]) == NOTHING, path

    page.evaluate("app.contentWindow.location.hash = 'everyone'")
    swipe(page, board(page).locator(".board-habit", has_text="Read"))
    board(page).get_by_role("button", name="Edit Read").tap()
    board(page).get_by_label("Name", exact=True).tap()
    expect(board(page).locator("#keyboard")).to_be_visible()
    assert page.frames[1].evaluate(CHECK, [64, 22]) == NOTHING

    page.frames[1].evaluate("location.hash = 'people'")
    expect(board(page).get_by_role("button", name="Log in")).to_be_visible()
    assert page.frames[1].evaluate(CHECK, [64, 22]) == NOTHING


def test_peoples_colors_stand_out_on_dark_cards(home: str, open_screen: OpenScreen) -> None:
    page = open_screen(home)
    page.locator("#theme").tap()
    expect(board(page).locator("html")).to_have_attribute("data-home-theme", "dark")

    faint = page.frames[1].evaluate(
        """async () => {
            const {COLORS} = await import('/habits/static/js/admin/forms.js');
            const cards = {bg: '#18223a', surface: '#232f4c', 'surface-2': '#34425f'};
            for (const [name, color] of Object.entries(cards)) {
              document.documentElement.style.setProperty(`--home-color-${name}`, color);
            }
            const canvas = document.createElement('canvas').getContext('2d');
            const light = color => {
              canvas.fillStyle = color;
              canvas.fillRect(0, 0, 1, 1);
              const [r, g, b] = [...canvas.getImageData(0, 0, 1, 1).data]
                .map(v => v / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
              return .2126 * r + .7152 * g + .0722 * b;
            };
            const contrast = (one, other) => {
              const [low, high] = [light(one), light(other)].sort((a, b) => a - b);
              return (high + .05) / (low + .05);
            };
            const mark = document.body.appendChild(document.createElement('i'));
            return [...COLORS, '#000000', '#ffffff'].flatMap(color => {
              mark.style = `--own: ${color}; background: var(--person); color: var(--on-person)`;
              const {backgroundColor, color: words} = getComputedStyle(mark);
              return [...Object.values(cards).map(card => [card, 3]), [words, 4.5]]
                .filter(([other, least]) => contrast(backgroundColor, other) < least)
                .map(([other]) => [color, other, contrast(backgroundColor, other)]);
            });
        }"""
    )
    assert faint == []


def test_a_phone_needs_less_room(home: str, open_screen: OpenScreen) -> None:
    page = at_size(open_screen, f"{home}/?screen=other", (390, 844))

    # Nobody is asked which screen this is, and a phone has its own keyboard.
    assert page.frames[1].evaluate(CHECK, [48, 16]) == NOTHING
    assert page.frames[1].evaluate("document.documentElement.dataset.keyboard") is None


def test_names_stay_whole_beside_a_week(
    service: BoardService, home: str, open_screen: OpenScreen
) -> None:
    rule = Rule(service.today(), Daily(), Checkbox())
    names = ("Interview prep", "Take vitamins", "Magnesium", "Strength training", "Meditation")
    for number, name in enumerate(names):
        service.store.add_habit(name, 1, rule, icon="*", sort_order=10 + number)
    vitamins, magnesium = (
        next(habit.id for habit in service.store.habits() if habit.name == name)
        for name in ("Take vitamins", "Magnesium")
    )
    service.order_habits([], Move(magnesium, vitamins))
    page = at_size(open_screen, home, DISPLAYS[0])
    page.evaluate("app.contentWindow.location.hash = 'person-1'")
    expect(board(page).locator(".week-grid")).to_be_visible()

    broken = page.frames[1].evaluate(
        """() => [...document.querySelectorAll('.grid-name > :last-child')].flatMap(name => {
            const text = name.firstChild;
            return [...text.data.matchAll(/\\S+/g)].filter(word => {
              const range = document.createRange();
              range.setStart(text, word.index);
              range.setEnd(text, word.index + word[0].length);
              return range.getClientRects().length > 1;
            }).map(word => word[0]);
        })"""
    )
    assert broken == []
