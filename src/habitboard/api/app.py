"""Application factory."""

from importlib.metadata import version

from fastapi import FastAPI
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from habitboard.admin import AdminService
from habitboard.api.admin_routes import add_auth_error_handlers, admin_router
from habitboard.api.embedding import embedding_router
from habitboard.api.live import LiveBoard
from habitboard.api.origin import OriginMiddleware
from habitboard.api.proxy import ProxyMiddleware
from habitboard.api.routes import add_error_handlers, api_router
from habitboard.auth import Auth
from habitboard.backup import Backups
from habitboard.config import Hosting
from habitboard.service import BoardService
from habitboard.web.pages import add_pages

SECURITY_HEADERS = {
    # Not "no-referrer", which would also hide where a change comes from. See OriginMiddleware.
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}


class HeadersMiddleware:
    """Adds headers without buffering, so live updates are sent straight away."""

    def __init__(self, app: ASGIApp, frame_ancestors: str) -> None:
        self._app = app
        self._headers = {
            "Content-Security-Policy": (
                "default-src 'self'; base-uri 'none'; form-action 'self'; "
                f"frame-ancestors {frame_ancestors}"
            ),
            **SECURITY_HEADERS,
        }

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(self._headers)
                # Browsers revalidate, so an upgrade shows up on every screen at the next load.
                headers.setdefault("Cache-Control", "no-cache")
            await send(message)

        await self._app(scope, receive, send_with_headers)


def create_app(
    service: BoardService,
    live: LiveBoard | None = None,
    auth: Auth | None = None,
    backups: Backups | None = None,
    hosting: Hosting | None = None,
) -> FastAPI:
    hosting = hosting or Hosting()
    auth = auth or Auth(service.store, service.now)
    admin = AdminService(service.store, service)
    app = FastAPI(
        title="Habitboard",
        version=version("habitboard"),
        # The default docs pages load scripts from a CDN; Habitboard never calls the internet.
        docs_url=None,
        redoc_url=None,
    )

    app.add_middleware(OriginMiddleware)
    app.add_middleware(HeadersMiddleware, frame_ancestors=hosting.frame_ancestors)
    app.add_middleware(
        ProxyMiddleware,
        base_path=hosting.base_path,
        trusted_proxies=hosting.trusted_proxies,
    )
    app.include_router(embedding_router(service))
    app.include_router(
        api_router(service, live or LiveBoard(service, hosting.manage_displays), auth)
    )
    app.include_router(admin_router(admin, auth, backups))
    add_error_handlers(app)
    add_auth_error_handlers(app)
    add_pages(app, service.store, hosting.keyboard_screens)
    return app
