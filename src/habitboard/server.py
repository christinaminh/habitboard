"""Runs the app, closing live connections cleanly when it stops."""

import socket

import uvicorn

from habitboard.api.app import create_app
from habitboard.api.live import LiveBoard
from habitboard.service import BoardService


class Server(uvicorn.Server):
    def __init__(self, service: BoardService, host: str, port: int) -> None:
        self._live = LiveBoard(service)
        super().__init__(
            uvicorn.Config(
                create_app(service, self._live),
                host=host,
                port=port,
                log_level="warning",
                timeout_graceful_shutdown=5,
            )
        )

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        # Screens stay connected, so waiting for them to finish would never end.
        self._live.close()
        await super().shutdown(sockets)
