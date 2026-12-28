"""Pushes the board to every open screen with Server-Sent Events."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime

from starlette.concurrency import run_in_threadpool

from habitboard.api.models import BoardOut
from habitboard.service import Board, BoardService, SetupRequiredError
from habitboard.web.pages import page_version

PING_SECONDS = 10
"""Screens treat a longer silence as a lost connection, so keep this below theirs."""


class LiveBoard:
    """Wakes connected screens when the board changes."""

    def __init__(
        self,
        service: BoardService,
        manage_displays: bool = True,
        ping_seconds: float = PING_SECONDS,
    ) -> None:
        self._service = service
        self._manage_displays = manage_displays
        self._ping_seconds = ping_seconds
        self._waiting: set[Callable[[], None]] = set()
        self._closed = False
        self._page = page_version()
        self._json: tuple[int, str] = (0, "")
        service.on_change(self._notify)

    def show(self, board: Board) -> BoardOut:
        """Return the board as clients get it."""
        return BoardOut.of(board, self._manage_displays)

    async def stream(self) -> AsyncIterator[str]:
        """Send the whole board now, after every change, and when the day resets."""
        changed = asyncio.Event()
        loop = asyncio.get_running_loop()

        def wake() -> None:
            # Changes are made on worker threads.
            loop.call_soon_threadsafe(changed.set)

        self._waiting.add(wake)
        try:
            yield _event("hello", json.dumps({"page": self._page}))
            sent = 0
            while not self._closed:
                changed.clear()
                revision, text, seconds_left = await run_in_threadpool(self._current)
                yield _event("ping", "") if revision == sent else _event("board", text)
                sent = revision
                try:
                    timeout = min(self._ping_seconds, max(seconds_left, 0.05))
                    await asyncio.wait_for(changed.wait(), timeout)
                except TimeoutError:
                    pass
        finally:
            self._waiting.discard(wake)

    def close(self) -> None:
        """End every stream, because the server is stopping. Screens reconnect by themselves."""
        self._closed = True
        self._notify()

    def _notify(self) -> None:
        for wake in list(self._waiting):
            wake()

    def _current(self) -> tuple[int, str, float]:
        """Return the board's revision and JSON, and the seconds until the day resets."""
        try:
            board = self._service.board()
        except SetupRequiredError:
            return -1, "null", self._ping_seconds
        if self._json[0] != board.revision:
            self._json = (board.revision, self.show(board).model_dump_json())
        left = (board.day_ends_at - datetime.now(UTC)).total_seconds()
        return board.revision, self._json[1], left


def _event(name: str, data: str) -> str:
    return f"event: {name}\ndata: {data}\n\n"
