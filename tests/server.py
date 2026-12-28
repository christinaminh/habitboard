"""Runs a real server for tests that need live connections."""

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

from habitboard.backup import Backups
from habitboard.config import Hosting
from habitboard.server import Server
from habitboard.service import BoardService


@contextmanager
def running(
    service: BoardService,
    port: int = 0,
    backups: Backups | None = None,
    hosting: Hosting | None = None,
) -> Iterator[str]:
    server = Server(service, "127.0.0.1", port, backups, hosting)
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            if not thread.is_alive():
                raise RuntimeError("the server did not start")
            time.sleep(0.01)
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join()
