import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta

import pytest
from playwright.sync_api import Locator, Page, expect

from habitboard.auth import hash_password
from habitboard.core.habits import Checkbox, Daily, Rule
from habitboard.service import BoardService
from tests.browser.conftest import OpenScreen, drag, edit, swipe
from tests.browser.test_admin import PASSWORD, log_in
from tests.browser.test_board import DONE, card, cell, names, rows
from tests.server import running

pytestmark = pytest.mark.browser

VITAMINS = ["Vitamins", "Vitamin D", "Fish oil", "Read"]


@pytest.fixture
def url(service: BoardService) -> Iterator[str]:
    """A board with two subtasks, in the order of VITAMINS."""
    store = service.store
    rule = Rule(service.today(), Daily(), Checkbox())
    for old in store.habits()[:2]:
        store.update_habit(replace(old, archived_on=service.today() - timedelta(days=1)))
    parent = store.add_habit("Vitamins", None, rule, sort_order=0)
    for order, name in enumerate(("Vitamin D", "Fish oil")):
        store.add_habit(name, None, rule, sort_order=order + 3, parent_id=parent.id)
    with running(service) as url:
        yield url


def subtasks(page: Page) -> Locator:
    return page.locator(".board-habit[data-parent] strong")


def test_finishing_subtasks_or_the_whole_habit(url: str, open_screen: OpenScreen) -> None:
    one, two = (open_screen(f"{url}/screen/living-room") for _ in range(2))
    expect(names(one)).to_have_text(VITAMINS)
    expect(subtasks(one)).to_have_text(VITAMINS[1:3])

    cell(one, "Vitamin D", "Ada").tap()
    for page in (one, two):
        expect(cell(page, "Vitamins", "Ada")).to_have_text("1/2")
        expect(cell(page, "Vitamins", "Ada")).not_to_have_class(DONE)
    cell(two, "Vitamins", "Ada").tap()
    for page in (one, two):
        for name in VITAMINS[:3]:
            expect(cell(page, name, "Ada")).to_have_class(DONE)
            expect(cell(page, name, "Bo")).not_to_have_class(DONE)

    # Undo leaves what was done before.
    two.get_by_role("button", name="Undo").tap()
    for page in (one, two):
        expect(cell(page, "Fish oil", "Ada")).not_to_have_class(DONE)
        expect(cell(page, "Vitamin D", "Ada")).to_have_class(DONE)

    cell(one, "Fish oil", "Ada").tap()
    for page in (one, two):
        expect(cell(page, "Vitamins", "Ada")).to_have_class(DONE)
    one.wait_for_timeout(450)  # Longer than the double-tap guard
    cell(one, "Fish oil", "Ada").tap()
    for page in (one, two):
        expect(cell(page, "Vitamins", "Ada")).to_have_text("1/2")


def test_a_tap_shows_at_once_what_the_server_will_do(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")
    page.route("**/api/v1/completions*", lambda route: None)  # It never answers.

    cell(page, "Vitamins", "Bo").tap()

    for name in VITAMINS[:3]:
        expect(cell(page, name, "Bo")).to_have_class(DONE)
    expect(cell(page, "Read", "Bo")).not_to_have_class(DONE)


def test_dropping_a_habit_onto_another(url: str, open_screen: OpenScreen) -> None:
    one, two = (open_screen(f"{url}/screen/living-room") for _ in range(2))
    marker = one.locator(".drop-marker")
    seen: list[str] = []

    def look() -> None:
        expect(one.locator(".drop-parent strong")).to_have_text("Vitamins")
        seen.append(marker.inner_text())

    drag(one, rows(one).last, rows(one).first, hold=0.5, share=0.5, meanwhile=look)

    assert seen == ["Subtask of Vitamins"]
    expect(marker).to_have_count(0)
    expect(one.get_by_text("Read is now part of Vitamins")).to_be_visible()
    for page in (one, two):
        expect(subtasks(page)).to_have_text(["Vitamin D", "Fish oil", "Read"])
    one.get_by_role("button", name="Undo").tap()
    for page in (one, two):
        expect(subtasks(page)).to_have_text(["Vitamin D", "Fish oil"])
        expect(names(page)).to_have_text(VITAMINS)


def test_dragging_a_subtask_out_and_between(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")
    seen: list[str] = []

    def look() -> None:
        seen.append(page.locator(".drop-marker").inner_text())

    drag(page, rows(page).nth(1), rows(page).last, hold=0.5, share=0.9, meanwhile=look)
    expect(names(page)).to_have_text(["Vitamins", "Fish oil", "Read", "Vitamin D"])
    expect(subtasks(page)).to_have_text(["Fish oil"])

    # Between the habit and its first subtask
    drag(page, rows(page).last, rows(page).nth(1), hold=0.5, share=0.2, meanwhile=look)
    expect(names(page)).to_have_text(VITAMINS)
    expect(subtasks(page)).to_have_text(["Vitamin D", "Fish oil"])
    assert seen == ["Its own habit", "Subtask of Vitamins"]


def test_a_habit_moves_with_its_subtasks(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")

    # It cannot become a subtask itself, so dropping it onto another habit only moves it.
    drag(page, rows(page).first, rows(page).last, hold=0.5, share=0.6)

    expect(names(page)).to_have_text(["Read", *VITAMINS[:3]])
    expect(subtasks(page)).to_have_text(VITAMINS[1:3])


def test_subtasks_on_a_persons_page(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room#person-1-today")

    card(page, "Vitamin D").locator(".habit-main").tap()
    expect(card(page, "Vitamins")).to_contain_text("1 of 2 subtasks")
    card(page, "Fish oil").locator(".habit-main").tap()
    expect(card(page, "Vitamins")).to_have_class(DONE)

    drag(page, card(page, "Read"), card(page, "Vitamins"), hold=0.5, share=0.5)
    expect(page.locator(".habit[data-parent]")).to_have_count(3)
    expect(card(page, "Vitamins")).not_to_have_class(DONE)


def test_folding_subtasks_away(url: str, open_screen: OpenScreen) -> None:
    page, other = (open_screen(f"{url}/screen/living-room") for _ in range(2))
    fold = page.get_by_role("button", name="Vitamins: 2 subtasks")
    expect(fold).to_have_attribute("aria-expanded", "true")

    fold.tap()
    expect(names(page)).to_have_text(["Vitamins", "Read"])
    expect(names(other)).to_have_text(VITAMINS)  # Each screen has its own.
    # The habit still finishes all of it, and shows part of it.
    cell(other, "Fish oil", "Ada").tap()
    expect(cell(page, "Vitamins", "Ada")).to_have_text("1/2")
    cell(page, "Vitamins", "Ada").tap()
    expect(cell(other, "Vitamin D", "Ada")).to_have_class(DONE)

    # The other pages and a reload keep it folded.
    page.reload()
    expect(names(page)).to_have_text(["Vitamins", "Read"])
    page.locator(".tab", has_text="Ada").tap()
    grid = page.locator(".grid-row .grid-name")
    expect(grid.filter(has_text="Vitamin D")).to_have_count(0)
    page.get_by_role("link", name="Today").tap()
    expect(card(page, "Vitamins")).to_be_visible()
    expect(card(page, "Fish oil")).to_have_count(0)
    page.get_by_role("link", name="Month").tap()
    expect(grid.filter(has_text="Vitamins")).to_be_visible()
    expect(grid.filter(has_text="Vitamin D")).to_have_count(0)

    # A new subtask unfolds it, to show where it went.
    page.locator(".tab", has_text="Everyone").tap()
    expect(names(page)).to_have_text(["Vitamins", "Read"])
    drag(page, rows(page).last, rows(page).first, hold=0.5, share=0.5)
    expect(subtasks(page)).to_have_text(["Vitamin D", "Fish oil", "Read"])


def test_subtasks_in_the_settings(service: BoardService, url: str, open_screen: OpenScreen) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(f"{url}/admin")
    log_in(page)
    nested = page.locator(".item[data-parent] strong")
    expect(nested).to_have_text(["Vitamin D", "Fish oil"])

    page.locator(".item-main", has_text="Read").tap()
    page.get_by_label("Part of").select_option("Vitamins")
    page.get_by_role("button", name="Save").tap()
    expect(nested).to_have_text(["Vitamin D", "Fish oil", "Read"])

    page.get_by_role("button", name="Move Vitamin D").press("ArrowLeft")
    expect(nested).to_have_text(["Fish oil", "Read"])
    expect(page.locator(".item[data-item] strong").last).to_have_text("Vitamin D")
    page.get_by_role("button", name="Move Vitamin D").press("ArrowRight")
    expect(nested).to_have_text(["Fish oil", "Read", "Vitamin D"])
    page.get_by_role("button", name="Move Vitamin D").press("ArrowUp")
    expect(nested).to_have_text(["Fish oil", "Vitamin D", "Read"])

    read = page.get_by_role("button", name="Move Read")
    drag(page, read, page.locator(".item").nth(1), share=0.2)
    expect(nested).to_have_text(["Read", "Fish oil", "Vitamin D"])

    # A habit with subtasks can be neither a subtask nor a count.
    page.locator(".item-main", has_text=re.compile("Vitamins")).tap()
    expect(page.get_by_label("Name", exact=True)).to_have_value("Vitamins")
    expect(page.get_by_label("Part of")).to_have_count(0)
    expect(page.get_by_text("Count up to a target")).to_have_count(0)
    page.get_by_role("button", name="Archive habit").tap()
    expect(nested).to_have_count(0)


def test_undoing_an_archive_brings_the_subtasks_back(
    service: BoardService, url: str, open_screen: OpenScreen
) -> None:
    service.store.save_password_hash(hash_password(PASSWORD))
    page = open_screen(f"{url}/screen/living-room")
    expect(names(page)).to_have_text(VITAMINS)
    edit(page, "Vitamins")
    page.get_by_role("button", name="Archive habit").tap()
    log_in(page)
    expect(names(page)).to_have_count(3)
    expect(subtasks(page)).to_have_count(0)

    page.get_by_role("button", name="Undo").tap()

    expect(names(page)).to_have_text(VITAMINS)
    expect(subtasks(page)).to_have_text(VITAMINS[1:3])


def test_sliding_a_row_shows_its_edit_button(url: str, open_screen: OpenScreen) -> None:
    page = open_screen(f"{url}/screen/living-room")
    row = rows(page).last
    button = page.get_by_role("button", name="Edit Read")
    open_row = page.locator(".is-open")

    # From the check marks at its end, without marking anything.
    swipe(page, row)
    expect(open_row).to_have_count(1)
    expect(button).to_be_in_viewport(ratio=0.9)
    expect(page.locator(".is-done")).to_have_count(0)
    # Touching the open row only closes it, and so does sliding back.
    cell(page, "Read", "Ada").tap()
    expect(open_row).to_have_count(0)
    expect(page.locator(".is-done")).to_have_count(0)
    swipe(page, row, start=0.5)
    expect(open_row).to_have_count(1)
    swipe(page, row, by=150, start=0.3)
    expect(open_row).to_have_count(0)
    # A little is not enough, and one row at a time is open.
    swipe(page, row, by=-30)
    expect(open_row).to_have_count(0)
    swipe(page, rows(page).first)
    swipe(page, row)
    expect(open_row).to_contain_text("Read")

    # The Tab key leads to the button without moving the list.
    button.focus()
    assert page.locator("#main").evaluate("main => main.scrollLeft") == 0
    # An update leaves it open, and a tap elsewhere counts.
    cell(page, "Vitamin D", "Ada").tap()
    expect(cell(page, "Vitamin D", "Ada")).to_have_class(DONE)
    expect(open_row).to_have_count(0)

    # Tapping a name does nothing on the board. A person's page has the button too.
    rows(page).last.locator("strong").tap()
    expect(page).to_have_url(re.compile("/screen/living-room"))
    page.goto(f"{url}/screen/living-room#person-1-today")
    swipe(page, card(page, "Read"))
    button.tap()
    expect(page.get_by_label("Name", exact=True)).to_have_value("Read")


def test_undoing_a_corrected_day(service: BoardService, url: str, open_screen: OpenScreen) -> None:
    today = service.today()
    parent, first, second = (h.id for h in service.store.habits() if h.name in VITAMINS[:3])
    service.complete("one", first, 1)
    page = open_screen(f"{url}/screen/living-room#person-1")
    day = {
        habit: page.locator(f'[data-key="day-{habit}-{today}"]')
        for habit in (parent, first, second)
    }
    done = re.compile(r"\bdone\b")

    day[parent].tap()
    for square in day.values():
        expect(square).to_have_class(done)
    expect(page.locator("#toast")).to_contain_text("Vitamins, ")
    page.get_by_role("button", name="Undo").tap()

    expect(day[second]).not_to_have_class(done)
    expect(day[parent]).not_to_have_class(done)
    expect(day[first]).to_have_class(done)
