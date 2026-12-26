"""REST API, version 1."""

from importlib.metadata import version
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from habitboard.api.models import BoardOut, CompletionIn, CompletionOut, ErrorOut, HealthOut
from habitboard.service import BoardService, SetupRequiredError
from habitboard.storage.store import NotAllowedError, NotFoundError

ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut, "description": "Not found"},
    409: {"model": ErrorOut, "description": "Not allowed, or the household is not set up yet"},
}


def api_router(service: BoardService) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    @router.get("/health", tags=["system"])
    def health() -> HealthOut:
        return HealthOut(status="ok", version=version("habitboard"))

    @router.get("/board", tags=["board"], responses={409: ERRORS[409]})
    def get_board() -> BoardOut:
        """Return everything a screen needs to show today."""
        return BoardOut.of(service.board())

    @router.post("/completions", tags=["completions"], responses=ERRORS)
    def complete(body: CompletionIn) -> CompletionOut:
        """Mark a habit done, or add to a count."""
        return CompletionOut.of(
            service.complete(body.id, body.habit_id, body.person_id, body.amount, body.day)
        )

    @router.delete("/completions/{completion_id}", tags=["completions"], responses=ERRORS)
    def undo(completion_id: str) -> CompletionOut:
        """Undo a completion. Repeating it is safe."""
        return CompletionOut.of(service.undo(completion_id))

    return router


def add_error_handlers(app: FastAPI) -> None:
    def respond(status: int, error: str, message: str) -> JSONResponse:
        return JSONResponse({"error": error, "message": message}, status)

    @app.exception_handler(NotFoundError)
    def not_found(request: Request, error: Exception) -> JSONResponse:
        return respond(404, "not_found", f"{error} was not found")

    @app.exception_handler(NotAllowedError)
    def not_allowed(request: Request, error: Exception) -> JSONResponse:
        return respond(409, "not_allowed", str(error))

    @app.exception_handler(SetupRequiredError)
    def setup_required(request: Request, error: Exception) -> JSONResponse:
        return respond(409, "setup_required", "the household is not set up yet")
