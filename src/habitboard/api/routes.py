"""REST API, version 1."""

from datetime import date
from importlib.metadata import version
from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from habitboard.api.admin_routes import is_admin
from habitboard.api.live import LiveBoard
from habitboard.api.models import (
    AmountIn,
    BoardOut,
    CompletionIn,
    CompletionOut,
    ErrorOut,
    HabitHistoryOut,
    HabitOrderIn,
    HealthOut,
    ScreenIn,
    ScreenOut,
    WhyIn,
)
from habitboard.auth import Auth
from habitboard.service import BoardService, Move, SetupRequiredError
from habitboard.storage.store import NotAllowedError, NotFoundError

ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut, "description": "Not found"},
    409: {"model": ErrorOut, "description": "Not allowed, or the household is not set up yet"},
}


REVISION_HEADER = "Habitboard-Revision"
"""On a change, the first board revision that includes it."""


def api_router(service: BoardService, live: LiveBoard, auth: Auth) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    @router.get("/health", tags=["system"])
    def health() -> HealthOut:
        return HealthOut(status="ok", version=version("habitboard"))

    @router.get("/board", tags=["board"], responses={409: ERRORS[409]})
    def get_board() -> BoardOut:
        """Return everything a screen needs to show today."""
        return BoardOut.of(service.board())

    @router.get(
        "/events",
        tags=["board"],
        response_class=StreamingResponse,
        responses={200: {"content": {"text/event-stream": {}}}},
    )
    async def events() -> StreamingResponse:
        """Stream the board with Server-Sent Events.

        A `board` event carries the same JSON as `GET /board`, sent on connecting and after every
        change. It is `null` before the household is set up. A `ping` arrives when nothing changes.
        """
        return StreamingResponse(live.stream(), media_type="text/event-stream")

    @router.post("/screens", tags=["screens"], status_code=201, responses=ERRORS)
    def add_screen(body: ScreenIn, response: Response) -> ScreenOut:
        """Register a screen, such as a tablet in the kitchen."""
        screen = ScreenOut.of(service.add_screen(body.name, body.default_person_id))
        response.headers[REVISION_HEADER] = str(service.revision)
        return screen

    @router.post("/completions", tags=["completions"], responses=ERRORS)
    def complete(body: CompletionIn, request: Request, response: Response) -> CompletionOut:
        """Mark a habit done, or add to a count. Days older than a week need an admin."""
        saved = service.complete(
            body.id,
            body.habit_id,
            body.person_id,
            body.amount,
            body.day,
            is_admin=is_admin(auth, request),
        )
        response.headers[REVISION_HEADER] = str(service.revision)
        return CompletionOut.of(saved)

    @router.delete("/completions/{completion_id}", tags=["completions"], responses=ERRORS)
    def undo(completion_id: str, request: Request, response: Response) -> CompletionOut:
        """Undo a completion. Repeating it is safe."""
        cancelled = service.undo(completion_id, is_admin=is_admin(auth, request))
        response.headers[REVISION_HEADER] = str(service.revision)
        return CompletionOut.of(cancelled)

    @router.get("/history", tags=["history"], responses=ERRORS)
    def history(person_id: int, start: date, end: date, request: Request) -> list[HabitHistoryOut]:
        """Return one person's days, up to 62 at a time."""
        found = service.history(person_id, start, end, is_admin=is_admin(auth, request))
        return [HabitHistoryOut.of(item) for item in found]

    @router.put(
        "/history/{habit_id}/{person_id}/{day}",
        tags=["history"],
        status_code=204,
        responses=ERRORS,
    )
    def set_amount(
        habit_id: int, person_id: int, day: date, body: AmountIn, request: Request
    ) -> None:
        """Correct how much was done on a day. Days older than a week need an admin."""
        service.set_amount(habit_id, person_id, day, body.amount, is_admin=is_admin(auth, request))

    @router.put("/habits/order", tags=["habits"], status_code=204, responses=ERRORS)
    def order_habits(body: HabitOrderIn, response: Response) -> None:
        """Put habits in this order. Any that are left out stay in place.

        Subtasks always follow the habit they belong to.
        """
        move = Move(body.move.habit_id, body.move.parent_id) if body.move else None
        service.order_habits(body.ids, move)
        response.headers[REVISION_HEADER] = str(service.revision)

    @router.put(
        "/habits/{habit_id}/reasons/{person_id}",
        tags=["habits"],
        status_code=204,
        responses=ERRORS,
    )
    def set_reason(habit_id: int, person_id: int, body: WhyIn) -> None:
        """Say why a habit matters to someone. It is shown to them after a miss."""
        service.set_reason(habit_id, person_id, body.why)

    @router.post(
        "/suggestions/{key}/accept", tags=["suggestions"], status_code=204, responses=ERRORS
    )
    def accept_suggestion(key: str) -> None:
        """Move a habit to where it is usually done. This only changes the order of the board."""
        service.accept_suggestion(key)

    @router.post(
        "/suggestions/{key}/dismiss", tags=["suggestions"], status_code=204, responses=ERRORS
    )
    def dismiss_suggestion(key: str) -> None:
        """Hide a suggestion for 90 days."""
        service.dismiss_suggestion(key)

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
