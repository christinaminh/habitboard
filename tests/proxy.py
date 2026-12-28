"""Serves the example home screen and the board at one address, as on a real display."""

import http.client
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parents[1]
SHELL = ROOT / "examples/shell"
SNIPPET = ROOT / "deploy/caddy/habits.caddy"
PREFIX = "/habits"


class Handler(SimpleHTTPRequestHandler):
    """Does what the Caddy snippet does, where Caddy is not installed."""

    def __init__(self, *args: object, board_port: int) -> None:
        self._board_port = board_port
        super().__init__(*args, directory=str(SHELL))  # type: ignore[arg-type]

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _forward(self) -> None:
        path, _, query = self.path.partition("?")
        if path == PREFIX:
            self.send_response(308)
            self.send_header("Location", f"{PREFIX}/?{query}")
            self.end_headers()
            return
        if not self.path.startswith(f"{PREFIX}/"):
            super().do_GET()
            return
        board = http.client.HTTPConnection("127.0.0.1", self._board_port)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        headers = {**self.headers, "X-Forwarded-Prefix": PREFIX, "X-Forwarded-For": "192.0.2.7"}
        try:
            board.request(self.command, self.path.removeprefix(PREFIX), body, headers)
            answer = board.getresponse()
            self.send_response(answer.status)
            for name, value in answer.getheaders():
                if name.lower() not in ("transfer-encoding", "connection", "date", "server"):
                    self.send_header(name, value)
            self.end_headers()
            while part := answer.read1():
                self.wfile.write(part)
        except OSError:
            pass  # The page or the server is gone.
        finally:
            board.close()

    do_GET = do_POST = do_PUT = do_DELETE = _forward


@contextmanager
def home_screen(board: str) -> Iterator[str]:
    board_port = int(board.rpartition(":")[2])
    if caddy := shutil.which("caddy"):
        with _caddy(caddy, board_port) as url:
            yield url
        return
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, board_port=board_port))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def _caddy(command: str, board_port: int) -> Iterator[str]:
    """Run the example with the snippet that is deployed, on free ports."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    snippet = SNIPPET.read_text("utf-8")
    example = (SHELL / "Caddyfile").read_text("utf-8")
    assert "127.0.0.1:8200" in snippet and "import ../../deploy/caddy/*.caddy" in example
    config = (
        example.replace("import ../../deploy/caddy/*.caddy", snippet)
        .replace("127.0.0.1:8200", f"127.0.0.1:{board_port}")
        .replace(":8000", f"http://127.0.0.1:{port}")
    )
    process = subprocess.Popen(
        [command, "run", "--adapter", "caddyfile", "--config", "-"],
        stdin=subprocess.PIPE,
        cwd=SHELL,
    )
    try:
        assert process.stdin
        process.stdin.write(config.encode())
        process.stdin.close()
        for _ in range(100):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.05)
        yield f"http://127.0.0.1:{port}"
    finally:
        process.terminate()
        process.wait()
