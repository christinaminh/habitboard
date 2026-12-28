"""Refuses changes that another website asks for in the browser of someone at home."""

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

READING = ("GET", "HEAD", "OPTIONS")


class OriginMiddleware:
    """Checks that a change comes from a page at the board's own address.

    Browsers always say which site a change comes from. Scripts and other programs say nothing, and
    may go on, because no website can make them send anything.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in READING:
            headers = Headers(scope=scope)
            if not is_own(headers.getlist("origin"), headers.get("host", "")):
                body = {"error": "wrong_origin", "message": "this came from another website"}
                await JSONResponse(body, 403)(scope, receive, send)
                return
        await self._app(scope, receive, send)


def is_own(origins: list[str], host: str) -> bool:
    """Whether there is no origin, or one with the same host and port. "null" is another one."""
    return all(urlsplit(origin).netloc.lower() == host.lower() != "" for origin in origins)
