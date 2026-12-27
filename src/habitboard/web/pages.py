"""Serves the board, the admin page and their static files."""

from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from habitboard.storage.store import Store

STATIC = Path(__file__).parent / "static"


def add_pages(app: FastAPI, store: Store) -> None:
    @app.get("/", include_in_schema=False)
    @app.get("/screen/{slug}", include_in_schema=False)
    def board() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/admin", include_in_schema=False)
    def admin() -> FileResponse:
        return FileResponse(STATIC / "admin.html")

    @app.get("/avatars/{image_id}.png", include_in_schema=False)
    def avatar(image_id: str) -> Response:
        # A new picture gets a new ID, so this one never changes.
        headers = {"Cache-Control": "private, max-age=31536000, immutable"}
        return Response(store.image(image_id), media_type="image/png", headers=headers)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
