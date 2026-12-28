"""Serves the board, the admin page and their static files."""

from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from habitboard.storage.store import Store

STATIC = Path(__file__).parent / "static"


def page_version(static: Path = STATIC) -> str:
    """Identify the page files, so that open screens notice when an upgrade changes them."""
    digest = sha256()
    for file in sorted(path for path in static.rglob("*") if path.is_file()):
        digest.update(file.relative_to(static).as_posix().encode() + b"\0")
        digest.update(sha256(file.read_bytes()).digest())
    return digest.hexdigest()[:16]


def page(name: str, request: Request) -> HTMLResponse:
    """Return a page with its files under the path where the board is served."""
    text = (STATIC / name).read_text("utf-8")
    text = text.replace('="/static/', f'="{request.scope.get("root_path", "")}/static/')
    text = text.replace("<html ", f'<html data-version="{version("habitboard")}" ', 1)
    return HTMLResponse(text)


def add_pages(app: FastAPI, store: Store) -> None:
    @app.get("/", include_in_schema=False)
    @app.get("/screen/{slug}", include_in_schema=False)
    def board(request: Request) -> HTMLResponse:
        return page("index.html", request)

    @app.get("/admin", include_in_schema=False)
    def admin(request: Request) -> HTMLResponse:
        return page("admin.html", request)

    @app.get("/avatars/{image_id}.png", include_in_schema=False)
    def avatar(image_id: str) -> Response:
        # A new picture gets a new ID, so this one never changes.
        headers = {"Cache-Control": "private, max-age=31536000, immutable"}
        return Response(store.image(image_id), media_type="image/png", headers=headers)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
