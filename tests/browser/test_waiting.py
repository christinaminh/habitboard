from pathlib import Path
from urllib.parse import quote

import pytest
from playwright.sync_api import expect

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
