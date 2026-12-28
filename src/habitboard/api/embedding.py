"""What a home screen or dashboard needs to know about the board. See docs/embedding.md."""

from importlib.metadata import version

from fastapi import APIRouter
from pydantic import BaseModel, Field

from habitboard.service import BoardService, SetupRequiredError

APP_ID = "habits"
CONTRACT = "1.0"


class ManifestOut(BaseModel):
    """Paths are relative to where the board is served."""

    id: str = APP_ID
    name: str = "Habitboard"
    shortName: str = "Habits"
    icon: str = "static/icon.svg"
    entry: str = "./"
    health: str = "healthz"
    badge: str = "badge"
    embeddable: bool = True
    orientations: list[str] = ["portrait", "landscape"]
    contract: str = Field(default=CONTRACT, description="Version of docs/display-contract.md")
    version: str


class LiveOut(BaseModel):
    status: str


class BadgeOut(BaseModel):
    count: int = Field(description="Check marks still open today, for everyone together")
    label: str | None = Field(default=None, description="Left out when nothing is open")


def embedding_router(service: BoardService) -> APIRouter:
    router = APIRouter(tags=["embedding"])

    @router.get("/manifest.json")
    def manifest() -> ManifestOut:
        return ManifestOut(version=version("habitboard"))

    @router.get("/healthz")
    def healthz() -> LiveOut:
        return LiveOut(status="ok")

    @router.get("/badge", response_model_exclude_none=True)
    def badge() -> BadgeOut:
        try:
            people = service.board().people
        except SetupRequiredError:
            return BadgeOut(count=0)
        count = sum(person.due - person.done for person in people)
        if not count:
            return BadgeOut(count=0)
        return BadgeOut(count=count, label=f"{count} habit{'s' * (count > 1)} left today")

    return router
