"""Serving the board under a path, such as /habits/, usually behind a reverse proxy."""

import re
from typing import cast

from starlette.types import ASGIApp, Receive, Scope, Send
from uvicorn._types import ASGI3Application
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

BASE_PATH = r"(/(?!\.{1,2}(/|$))[A-Za-z0-9._~-]+)*"
"""Empty, or something like /habits, without a slash at the end."""


class ProxyMiddleware:
    """Finds out under which path, and for whom, a proxy passes a request on.

    Only believes proxies that are trusted, because anyone else could send the same headers. The
    proxy may leave the path out of the address or keep it.
    """

    def __init__(self, app: ASGIApp, base_path: str = "", trusted_proxies: str = "") -> None:
        self._base_path = base_path
        self._app = ProxyHeadersMiddleware(cast(ASGI3Application, app), trusted_proxies)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            base = self._forwarded_prefix(scope) or self._base_path
            path = scope["path"]
            if base and path != base and not path.startswith(f"{base}/"):
                path = base + path
            scope = {**scope, "root_path": base, "path": f"{base}/" if path == base else path}
        await cast(ASGIApp, self._app)(scope, receive, send)

    def _forwarded_prefix(self, scope: Scope) -> str:
        client = scope.get("client")
        if not client or client[0] not in self._app.trusted_hosts:
            return ""
        for name, value in scope["headers"]:
            if name == b"x-forwarded-prefix":
                prefix = value.decode("latin1").strip().rstrip("/")
                return prefix if re.fullmatch(BASE_PATH, prefix) else ""
        return ""
