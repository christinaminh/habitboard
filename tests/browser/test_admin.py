import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from habitboard.auth import hash_password
from habitboard.backup import Backups
from habitboard.service import BoardService
from habitboard.storage.database import Database
from tests.browser.conftest import OpenScreen, drag, edit
from tests.server import running
from tests.unit.test_images import PNG

pytestmark = pytest.mark.browser

PASSWORD = "a long password"


def log_in(page: Page) -> None:
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Log in").tap()


def test_setup_then_first_habit(empty: BoardService, open_screen: OpenScreen) -> None:
    with running(empty) as url:
        screen = open_screen(f"{url}/screen/kitchen")
        expect(screen.get_by_text("Welcome to Habitboard")).to_be_visible()

        page = open_screen(f"{url}/admin")
        page.get_by_label("Household name").fill("Home")
        page.get_by_role("button", name="Next").tap()
        page.get_by_label("Person 1").fill("Ada")
        page.get_by_label("Person 2").fill("Bo")
        page.get_by_role("button", name="Next").tap()
        page.get_by_label("Password", exact=True).or_(page.locator("input").first).first.fill(
            PASSWORD
        )
        page.get_by_label("Password again").fill("something else")
        page.get_by_role("button", name="Finish").tap()
        expect(page.get_by_text("The two passwords are different")).to_be_visible()
        page.get_by_label("Password again").fill(PASSWORD)
        page.get_by_role("button", name="Finish").tap()

        page.get_by_role("button", name="Add a habit").tap()
        page.get_by_label("Name", exact=True).fill("Drink water")
        page.get_by_role("button", name="💧").tap()
        page.get_by_text("Count up to a target").tap()
        page.get_by_label("Target", exact=True).fill("6")
        page.get_by_label("Of what?").fill("glasses")
        page.get_by_role("button", name="Save").tap()

        expect(page.locator(".item", has_text="Drink water")).to_contain_text("6 glasses")
        # The waiting screen joined by itself, named after its address.
        expect(screen.get_by_text("This is the Kitchen screen")).to_be_visible()
        expect(screen.locator(".cell")).to_have_count(2)


def test_managing_habits(service: BoardService, url: str, open_screen: OpenScreen) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    screen, page = open_screen(f"{url}/screen/living-room"), open_screen(f"{url}/admin")
    log_in(page)

    page.get_by_role("button", name="Read").first.tap()
    page.get_by_label("Name", exact=True).fill("Read a book")
    page.get_by_role("button", name="Certain days").tap()
    for day in ("Sat", "Sun"):
        page.get_by_role("button", name=day).tap()
    page.get_by_role("button", name="Evening").tap()
    page.get_by_label("Right after what?").fill("After dinner")
    page.get_by_role("button", name="Save").tap()
    expect(page.locator(".item", has_text="Read a book")).to_contain_text("Mon, Tue, Wed, Thu, Fri")
    read = page.locator(".item", has_text="Read a book")
    expect(read.get_by_role("img", name="Evening")).to_be_visible()

    page.get_by_role("button", name="Move Water").press("ArrowUp")
    expect(page.locator(".item strong").first).to_have_text("Water")
    expect(screen.locator(".board-habit strong").first).to_have_text("Water")
    expect(page.get_by_role("button", name="Move Water")).to_be_focused()
    drag(page, page.get_by_role("button", name="Move Water"), page.locator(".item").last)
    expect(page.locator(".item strong").last).to_have_text("Water")
    expect(screen.locator(".board-habit strong").last).to_have_text("Water")

    page.locator(".item-main", has_text="Water").tap()
    page.get_by_role("button", name="Archive habit").tap()
    expect(screen.get_by_text("Water")).to_have_count(0)
    page.get_by_role("button", name="Restore Water").tap()
    expect(screen.get_by_text("Water")).to_have_count(1)


def test_editing_a_habit_from_its_row(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page, other = (open_screen(f"{url}/screen/living-room") for _ in range(2))

    # No password is needed.
    edit(page, "Read")
    expect(page.get_by_label("Name", exact=True)).to_have_value("Read")
    expect(page.locator("#nav a")).to_have_count(1)
    page.get_by_label("Name", exact=True).fill("Read a book")
    page.get_by_role("button", name="Save").tap()

    expect(page).to_have_url(re.compile("/screen/living-room"))
    for screen in (page, other):
        expect(screen.locator(".board-name", has_text="Read a book")).to_be_visible()
    expect(page.locator(".cell.is-done")).to_have_count(0)

    # Taking it off the board needs one, and goes on after the login.
    edit(page, "Read a book")
    page.get_by_role("button", name="Archive habit").tap()
    expect(page.get_by_text("Taking Read a book off the board needs")).to_be_visible()
    log_in(page)
    expect(page).to_have_url(re.compile("/screen/living-room"))
    expect(other.locator(".board-name", has_text="Read a book")).to_have_count(0)

    page.get_by_role("button", name="Undo").tap()
    for screen in (page, other):
        expect(screen.locator(".board-name", has_text="Read a book")).to_be_visible()

    # Canceling leads back too.
    edit(page, "Water")
    page.get_by_role("button", name="Cancel").tap()
    expect(page).to_have_url(re.compile("/screen/living-room"))

    # Looking around in the settings first keeps the editor there.
    edit(page, "Water")
    page.get_by_role("link", name="Habits").tap()
    page.locator(".item-main", has_text="Water").tap()
    page.get_by_role("button", name="Cancel").tap()
    expect(page.locator(".item[data-item]")).to_have_count(3)


def test_changes_are_not_lost_by_leaving(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")
    name = page.get_by_label("Name", exact=True)
    back = page.get_by_role("link", name="Board")

    edit(page, "Water")
    expect(page.get_by_role("button", name="Save")).to_be_in_viewport()
    name.fill("Drink")
    back.tap()
    page.get_by_role("button", name="Keep editing").tap()
    expect(name).to_have_value("Drink")
    back.tap()
    page.get_by_role("dialog").get_by_role("button", name="Save").tap()
    expect(page.locator(".board-name", has_text="Drink")).to_be_visible()

    edit(page, "Drink")
    name.fill("Something else")
    back.tap()
    page.get_by_role("button", name="Discard").tap()
    expect(page.locator(".board-name", has_text="Drink")).to_be_visible()

    # Without changes there is nothing to ask.
    edit(page, "Drink")
    expect(name).to_have_value("Drink")
    back.tap()
    expect(page.locator(".board-name", has_text="Drink")).to_be_visible()


def test_adding_a_habit_from_the_board(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(f"{url}/screen/living-room")
    page.get_by_role("button", name="Add a habit").tap()
    expect(page.get_by_text("Adding a habit needs the admin password")).to_be_visible()
    log_in(page)
    page.get_by_label("Name", exact=True).fill("Floss")
    page.get_by_role("button", name="Save").tap()

    expect(page).to_have_url(re.compile("/screen/living-room"))
    expect(page.locator(".board-name", has_text="Floss")).to_be_visible()


def test_editing_without_a_connection_stays_on_the_board(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")
    page.route("**/api/v1/session", lambda route: route.abort())

    edit(page, "Read")

    expect(page.locator("#toast")).to_be_visible()
    expect(page.locator("#toast span")).to_have_count(1)
    expect(page).to_have_url(re.compile("/screen/living-room"))


def test_choosing_what_research_says(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(f"{url}/admin")
    log_in(page)
    page.get_by_role("button", name="Add a habit").tap()
    expect(page.get_by_text("No study will be shown")).to_be_visible()

    page.get_by_label("Name", exact=True).fill("Walk the dog")
    page.get_by_label("Name", exact=True).press("Tab")
    expect(page.get_by_role("link", name="Lancet Public Health")).to_be_visible()
    page.get_by_label("What research says").select_option("Time outdoors")
    expect(page.get_by_role("link", name="Scientific Reports")).to_be_visible()
    page.get_by_role("button", name="Save").tap()

    page.get_by_role("button", name="Walk the dog").first.tap()
    expect(page.get_by_label("What research says")).to_have_value("nature")


def test_managing_people_and_screens(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    screen, page = open_screen(f"{url}/screen/living-room"), open_screen(f"{url}/admin#people")
    log_in(page)

    page.get_by_role("button", name="Add a person").tap()
    page.get_by_label("Name", exact=True).fill("Kit")
    page.get_by_role("button", name="Picture").tap()
    page.get_by_label("Picture").last.set_input_files(
        {"name": "kit.png", "mimeType": "image/png", "buffer": PNG}
    )
    expect(page.locator(".preview img")).to_be_visible()
    page.get_by_role("button", name="Save").tap()
    expect(screen.locator(".person-head", has_text="Kit").locator("img")).to_be_visible()

    page.locator(".item-main", has_text="Bo").tap()
    page.get_by_role("button", name="Archive person").tap()
    expect(screen.locator(".person-head")).to_have_count(2)
    page.get_by_role("button", name="Restore Bo").tap()
    expect(screen.locator(".person-head")).to_have_count(3)

    page.get_by_role("link", name="Screens").tap()
    page.locator(".item-main", has_text="Living room").tap()
    page.get_by_label("Name", exact=True).fill("Lounge")
    page.get_by_role("button", name="Save").tap()
    expect(page.get_by_text("Lounge saved")).to_be_visible()
    expect(screen.get_by_text("Lounge")).to_be_visible()

    page.get_by_role("link", name="Settings").tap()
    page.get_by_label("Household name").fill("Cabin")
    page.get_by_role("button", name="Save").tap()
    expect(page.get_by_text("Settings saved")).to_be_visible()

    with page.expect_download() as download:
        page.get_by_role("link", name="Download everything").tap()
    page.get_by_role("link", name="Habits").tap()
    page.locator(".item-main", has_text="Read").tap()
    page.get_by_role("button", name="Archive habit").tap()
    expect(screen.locator(".board-habit", has_text="Read")).to_have_count(0)
    page.get_by_role("link", name="Settings").tap()
    page.get_by_label("Replace with a downloaded file").set_input_files(download.value.path())
    page.get_by_role("button", name="Replace everything").tap()
    expect(screen.locator(".board-habit", has_text="Read")).to_have_count(1)

    expect(page.get_by_role("heading", name="People")).to_be_visible()
    page.get_by_role("link", name="Settings").tap()
    page.get_by_role("button", name="Log out").tap()
    expect(page.get_by_role("button", name="Log in")).to_be_visible()


def test_backups_in_the_settings(
    service: BoardService, open_screen: OpenScreen, tmp_path: Path
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    folder = tmp_path / "backups"
    folder.write_text("in the way")
    backups = Backups(Database(tmp_path / "habitboard.db"), folder, service.today)
    with running(service, backups=backups) as url:
        page = open_screen(f"{url}/admin")
        log_in(page)
        page.get_by_role("link", name="Settings").or_(
            page.get_by_role("button", name="Settings")
        ).first.tap()
        page.get_by_role("button", name="Back up now").tap()
        expect(page.get_by_text("The last backup did not work")).to_be_visible()

        folder.unlink()
        page.get_by_role("button", name="Back up now").tap()
        expect(page.get_by_text("Last backup:")).to_be_visible()
        expect(page.get_by_text("The last backup did not work")).to_have_count(0)
        page.screenshot(path=tmp_path / "settings.png", full_page=True)


def type_on_screen(page: Page, text: str) -> None:
    for letter in text:
        name = "Space" if letter == " " else letter
        page.locator("#keyboard").get_by_role("button", name=name, exact=True).tap()


def test_setup_on_a_wall_screen_without_a_keyboard(
    empty: BoardService, open_screen: OpenScreen
) -> None:
    with running(empty) as url:
        page = open_screen(f"{url}/screen/living-room?keyboard=on")
        expect(page).to_have_url(f"{url}/screen/living-room")
        code = page.get_by_role("img", name="QR code")
        assert code.evaluate("image => image.decode().then(() => image.naturalWidth)") > 0
        keyboard = page.locator("#keyboard")

        page.get_by_role("link", name="Set up Habitboard").tap()
        page.get_by_label("Household name").tap()
        type_on_screen(page, "Home")
        expect(page.get_by_label("Household name")).to_have_value("Home")
        keyboard.get_by_role("button", name="Done").tap()
        expect(keyboard).to_be_hidden()
        page.get_by_role("button", name="Next").tap()

        page.get_by_label("Person 1").tap()
        type_on_screen(page, "Adaa")
        keyboard.get_by_role("button", name="Delete").tap()
        keyboard.get_by_role("button", name="Next").tap()
        keyboard.get_by_role("button", name="áü").tap()
        type_on_screen(page, "Ö")
        expect(page.get_by_label("Person 2")).to_have_value("Ö")
        # Straight to the next step, with the keyboard still open.
        page.locator("form > .actions").get_by_role("button", name="Next").tap()
        expect(page.get_by_text("Step 3 of 3")).to_be_visible()
        expect(keyboard).to_be_hidden()

        first, second = page.locator("input").nth(0), page.locator("input").nth(1)
        first.tap()
        type_on_screen(page, "short")
        second.tap()
        type_on_screen(page, "short")
        keyboard.get_by_role("button", name="Done").tap()
        page.get_by_role("button", name="Finish").tap()
        expect(page.get_by_role("alert")).to_have_text("At least 8 characters")
        for field in (first, second):
            field.tap()
            type_on_screen(page, "er one")
        keyboard.get_by_role("button", name="Show").tap()
        expect(second).to_have_value("shorter one")
        expect(second).to_have_attribute("type", "text")
        keyboard.get_by_role("button", name="Done").tap()
        expect(second).to_have_attribute("type", "password")
        page.get_by_role("button", name="Finish").tap()

        expect(page).to_have_url(f"{url}/screen/living-room")
        expect(page.get_by_text("This is the Living room screen")).to_be_visible()
        assert [person.name for person in empty.store.people()] == ["Ada", "Ö"]

        page.get_by_role("button", name="Add a habit").tap()
        page.get_by_label("Name", exact=True).tap()
        type_on_screen(page, "Read")
        keyboard.get_by_role("button", name="Next").tap()
        expect(page.get_by_role("link", name="Social Science & Medicine")).to_be_visible()


def test_emojis_on_a_wall_screen(service: BoardService, url: str, open_screen: OpenScreen) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(f"{url}/screen/living-room?keyboard=on")
    keyboard = page.locator("#keyboard")
    name, icon = (page.get_by_label(label, exact=True) for label in ("Name", "Icon"))
    page.get_by_role("button", name="Add a habit").tap()
    log_in(page)

    def tap(key: str) -> None:
        keyboard.get_by_role("button", name=key, exact=True).tap()

    # In a name they are text like any other, and are deleted in one piece.
    name.tap()
    type_on_screen(page, "Fly")
    for key in ("Emojis", "People", "\U0001f9d1\u200d\U0001f373", "Places and travel", "✈️"):
        tap(key)
    expect(name).to_have_value("Fly\U0001f9d1\u200d\U0001f373✈️")
    tap("Delete")
    tap("Delete")
    expect(name).to_have_value("Fly")
    tap("abc")
    type_on_screen(page, "ing")
    expect(name).to_have_value("Flying")

    # The icon's keyboard opens on them, and the last one tapped counts.
    icon.tap()
    expect(icon).to_be_in_viewport()
    tap("Food and drink")
    tap("🥦")
    emojis = keyboard.locator(".emojis")
    middle = page.viewport_size["width"] / 2 if page.viewport_size else 0
    box = emojis.bounding_box()
    assert box
    client = page.context.new_cdp_session(page)
    client.send(
        "Input.synthesizeScrollGesture",
        {"x": middle, "y": box["y"] + box["height"] / 2, "yDistance": -120, "speed": 600},
    )
    assert emojis.evaluate("list => list.scrollTop") > 50
    expect(icon).to_have_value("🥦")
    expect(icon).to_be_focused()
    tap("🫖")
    expect(icon).to_have_value("🫖")
    keyboard.get_by_role("button", name=re.compile("Next|Done")).tap()
    page.get_by_role("button", name="Save").tap()

    expect(page.locator(".board-habit", has_text="Flying")).to_contain_text("🫖")


def test_every_emoji_is_a_single_one(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")
    groups = page.evaluate(
        """async () => {
            const {emojiGroups} = await import('/static/js/emojis.js');
            const characters = new Intl.Segmenter();
            return emojiGroups().map(([name, emojis]) => emojis.map(emoji => ({
                emoji, length: emoji.length, parts: [...characters.segment(emoji)].length,
                isEmoji: /^\\p{RGI_Emoji}$/v.test(emoji),
            })));
        }"""
    )
    emojis = [item for group in groups for item in group]
    assert [item for item in emojis if item["parts"] != 1 or not item["isEmoji"]] == []
    assert max(item["length"] for item in emojis) <= 16  # As much as an icon may have
    assert len({item["emoji"] for item in emojis}) == len(emojis)


def test_a_wall_screen_logs_out_when_left_alone(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(f"{url}/admin?from=/screen/bedroom")
    log_in(page)
    page.get_by_role("link", name="Board").tap()
    expect(page).to_have_url(f"{url}/screen/bedroom")
    page.wait_for_timeout(1500)  # This screen is idle after a second.

    page.goto(f"{url}/admin")

    expect(page.get_by_role("button", name="Log in")).to_be_visible()


def test_no_keyboard_where_nobody_asked_for_one(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(url)

    page.get_by_label("Screen name").tap()

    expect(page.locator("#keyboard")).to_have_count(0)
