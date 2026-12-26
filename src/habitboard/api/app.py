"""FastAPI application factory."""

from importlib.metadata import version

from fastapi import FastAPI
from pydantic import BaseModel


class Health(BaseModel):
    status: str
    version: str


def create_app() -> FastAPI:
    app_version = version("habitboard")
    # The default docs pages load scripts from a CDN; Habitboard never calls the internet.
    app = FastAPI(title="Habitboard", version=app_version, docs_url=None, redoc_url=None)

    @app.get("/api/v1/health")
    def health() -> Health:
        return Health(status="ok", version=app_version)

    return app
