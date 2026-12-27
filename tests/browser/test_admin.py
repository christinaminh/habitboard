import pytest
from playwright.sync_api import Page, expect

from habitboard.auth import hash_password
from habitboard.service import BoardService
from tests.browser.conftest import OpenScreen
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
        expect(screen.get_by_role("heading", name="Which screen is this?")).to_be_visible()
        screen.get_by_role("button", name="Add this screen").tap()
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
    expect(page.get_by_role("heading", name="Evening")).to_be_visible()

    page.get_by_role("button", name="Move Water up").tap()
    expect(page.locator(".item strong").nth(1)).to_have_text("Water")
    expect(screen.locator(".board-habit strong").last).to_have_text("Stretch")

    page.locator(".item-main", has_text="Water").tap()
    page.get_by_role("button", name="Archive habit").tap()
    expect(screen.get_by_text("Water")).to_have_count(0)
    page.get_by_role("button", name="Restore Water").tap()
    expect(screen.get_by_text("Water")).to_have_count(1)


def test_choosing_what_research_says(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(f"{url}/admin")
    log_in(page)
    page.get_by_role("button", name="Add a habit").tap()
    expect(page.get_by_text("No study will be shown")).to_be_visible()

    page.get_by_label("Name", exact=True).fill("Walk the dog")
    page.get_by_label("Why does it matter to you?").fill("Fresh air together")
    expect(page.get_by_role("link", name="Lancet Public Health")).to_be_visible()
    page.get_by_label("What research says").select_option("Time outdoors")
    expect(page.get_by_role("link", name="Scientific Reports")).to_be_visible()
    page.get_by_role("button", name="Save").tap()

    page.get_by_role("button", name="Walk the dog").first.tap()
    expect(page.get_by_label("What research says")).to_have_value("nature")
    expect(page.get_by_label("Why does it matter to you?")).to_have_value("Fresh air together")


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
