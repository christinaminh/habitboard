"""Runs the app, closing live connections cleanly when it stops."""

import socket

import uvicorn

from habitboard.api.app import create_app
from habitboard.api.live import LiveBoard
from habitboard.backup import Backups
from habitboard.config import Hosting
from habitboard.service import BoardService


class Server(uvicorn.Server):
    def __init__(
        self,
        service: BoardService,
        host: str,
        port: int,
        backups: Backups | None = None,
        hosting: Hosting | None = None,
    ) -> None:
        self._backups = backups
        hosting = hosting or Hosting()
        self._live = LiveBoard(service, hosting.manage_displays)
        super().__init__(
            uvicorn.Config(
                create_app(service, self._live, backups=backups, hosting=hosting),
                host=host,
                port=port,
                log_level="warning",
                proxy_headers=False,  # The app does this, for the proxies in the settings.
                timeout_graceful_shutdown=5,
            )
        )

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self._backups and self.started:
            self._backups.start()

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        # Screens stay connected, so waiting for them to finish would never end.
        self._live.close()
        if self._backups:
            self._backups.stop()
        await super().shutdown(sockets)
