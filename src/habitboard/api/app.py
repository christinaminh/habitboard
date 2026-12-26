"""Application factory."""

from collections.abc import Awaitable, Callable
from importlib.metadata import version

from fastapi import FastAPI, Request, Response

from habitboard.api.routes import add_error_handlers, api_router
from habitboard.service import BoardService
from habitboard.web.pages import add_pages

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def create_app(service: BoardService) -> FastAPI:
    app = FastAPI(
        title="Habitboard",
        version=version("habitboard"),
        # The default docs pages load scripts from a CDN; Habitboard never calls the internet.
        docs_url=None,
        redoc_url=None,
    )

    @app.middleware("http")
    async def add_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        # Browsers revalidate, so an upgrade shows up on every screen at the next load.
        response.headers.setdefault("Cache-Control", "no-cache")
        return response

    app.include_router(api_router(service))
    add_error_handlers(app)
    add_pages(app)
    return app
