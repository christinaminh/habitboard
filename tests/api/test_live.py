"""Live updates, tested over real connections to a running server."""

import json
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx2
import pytest

from habitboard.core.habits import Checkbox, Count, Daily, Rule
from habitboard.core.household import Household
from habitboard.service import BoardService
from habitboard.storage.store import Store
from tests.server import running


class Screen:
    """A connected display that reads board events."""

    def __init__(self, response: httpx2.Response) -> None:
        self._lines = response.iter_lines()

    def next_board(self) -> Any:
        name = ""
        for line in self._lines:
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: ") and name == "board":
                return json.loads(line.removeprefix("data: "))
        raise AssertionError("the connection closed")


@pytest.fixture
def service(store: Store) -> BoardService:
    store.save_household(Household("Demo", ZoneInfo("UTC")))
    person = store.add_person("Ada", "#0f766e")
    start = datetime.now(UTC).date() - timedelta(days=2)
    store.add_habit("Stretch", person.id, Rule(start, Daily(), Checkbox()))
    store.add_habit("Water", None, Rule(start, Daily(), Count(8)))
    return BoardService(store)


def tap(url: str, key: str, habit: int = 1) -> httpx2.Response:
    body = {"id": f"tap-{key:0>8}", "habit_id": habit, "person_id": 1}
    return httpx2.post(f"{url}/api/v1/completions", json=body).raise_for_status()


def test_every_screen_sees_a_tap_within_a_second(service: BoardService) -> None:
    with running(service) as url, httpx2.Client(timeout=5) as http:
        streams = [http.stream("GET", f"{url}/api/v1/events") for _ in range(3)]
        screens = [Screen(stream.__enter__()) for stream in streams]
        assert [s.next_board()["habits"][0]["people"][0]["status"] for s in screens] == [
            "pending"
        ] * 3

        start = time.monotonic()
        response = tap(url, "a")
        boards = [screen.next_board() for screen in screens]

        assert time.monotonic() - start < 1
        assert [b["habits"][0]["people"][0]["status"] for b in boards] == ["done"] * 3
        assert all(b == boards[0] for b in boards)
        assert boards[0]["revision"] >= int(response.headers["habitboard-revision"])
        for stream in streams:
            stream.__exit__(None, None, None)


def test_screens_agree_after_many_taps_at_once(service: BoardService) -> None:
    with (
        running(service) as url,
        httpx2.stream("GET", f"{url}/api/v1/events", timeout=5) as one,
        httpx2.stream("GET", f"{url}/api/v1/events", timeout=5) as two,
    ):
        threads = [threading.Thread(target=tap, args=(url, str(n), 2)) for n in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        for screen in (Screen(one), Screen(two)):
            # The last tap can arrive one revision early, if the board was built as it was saved.
            while (board := screen.next_board())["revision"] < service.revision:
                pass
            assert board["habits"][1]["people"][0]["amount"] == 12


def test_reconnecting_brings_a_screen_up_to_date(service: BoardService) -> None:
    with running(service) as url:
        with httpx2.stream("GET", f"{url}/api/v1/events", timeout=5) as stream:
            Screen(stream).next_board()
        tap(url, "a")
        with httpx2.stream("GET", f"{url}/api/v1/events", timeout=5) as stream:
            assert Screen(stream).next_board()["habits"][0]["people"][0]["status"] == "done"


def test_before_setup_the_board_is_null(store: Store) -> None:
    with (
        running(BoardService(store)) as url,
        httpx2.stream("GET", f"{url}/api/v1/events", timeout=5) as stream,
    ):
        assert Screen(stream).next_board() is None


def test_server_stops_quickly_and_quietly(
    service: BoardService, caplog: pytest.LogCaptureFixture
) -> None:
    with running(service) as url, httpx2.Client(timeout=5) as http:
        stream = http.stream("GET", f"{url}/api/v1/events")
        Screen(stream.__enter__()).next_board()
        start = time.monotonic()

    assert time.monotonic() - start < 2
    assert not caplog.records
