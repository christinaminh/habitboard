"""Setup, login and the admin API."""

import socket
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse

from habitboard.admin import AdminService
from habitboard.api.admin_models import (
    AdminHabitOut,
    HabitEdit,
    HabitIn,
    OrderIn,
    PasswordChangeIn,
    PasswordIn,
    SessionOut,
    SetupIn,
)
from habitboard.api.models import ErrorOut
from habitboard.auth import (
    SESSION_LENGTH,
    Auth,
    LoginRequiredError,
    TooManyAttemptsError,
    WrongPasswordError,
    csrf_token,
)

COOKIE = "habitboard_session"
CSRF_HEADER = "Habitboard-CSRF"

ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorOut, "description": "Not logged in, or the wrong password"},
    404: {"model": ErrorOut, "description": "Not found"},
    409: {"model": ErrorOut, "description": "Not allowed"},
}


def is_admin(auth: Auth, request: Request) -> bool:
    """Whether a request comes from someone logged in. Changes also need the CSRF token."""
    token = request.cookies.get(COOKIE)
    if token is None or not auth.is_logged_in(token):
        return False
    if request.method in ("GET", "HEAD"):
        return True
    return request.headers.get(CSRF_HEADER) == csrf_token(token)


def admin_router(admin: AdminService, auth: Auth) -> APIRouter:
    def require_admin(request: Request) -> None:
        if not is_admin(auth, request):
            raise LoginRequiredError

    def set_cookie(response: Response, token: str) -> None:
        response.set_cookie(
            COOKIE,
            token,
            max_age=int(SESSION_LENGTH.total_seconds()),
            httponly=True,
            samesite="strict",
        )

    def session(request: Request, token: str | None) -> SessionOut:
        logged_in = token is not None and auth.is_logged_in(token)
        return SessionOut(
            needs_setup=admin.needs_setup(),
            logged_in=logged_in,
            csrf_token=csrf_token(token) if token and logged_in else None,
            address=_address(request),
        )

    public = APIRouter(prefix="/api/v1", tags=["login"])
    private = APIRouter(
        prefix="/api/v1/admin",
        tags=["admin"],
        dependencies=[Depends(require_admin)],
        responses=ERRORS,
    )

    @public.get("/session")
    def get_session(request: Request) -> SessionOut:
        """Say whether setup or a login is needed."""
        return session(request, request.cookies.get(COOKIE))

    @public.post("/setup", status_code=201, responses={409: ERRORS[409]})
    def set_up(body: SetupIn, request: Request, response: Response) -> SessionOut:
        """Create the household and the admin password. Works once, on a new install."""
        people = [person.to_domain() for person in body.people]
        admin.set_up(body.household.to_domain(), body.password, people)
        token = auth.start_session()
        set_cookie(response, token)
        return session(request, token)

    @public.post("/session", responses={401: ERRORS[401], 429: {"model": ErrorOut}})
    def login(body: PasswordIn, request: Request, response: Response) -> SessionOut:
        token = auth.login(body.password, _client(request))
        set_cookie(response, token)
        return session(request, token)

    @private.delete("/session", status_code=204)
    def logout(request: Request, response: Response) -> None:
        auth.logout(request.cookies[COOKIE])
        response.delete_cookie(COOKIE)

    @private.put("/password", responses={429: {"model": ErrorOut}})
    def change_password(body: PasswordChangeIn, request: Request, response: Response) -> SessionOut:
        """Change the password. Every other device is logged out."""
        token = auth.change_password(body.current, body.new, _client(request))
        set_cookie(response, token)
        return session(request, token)

    @private.get("/habits")
    def habits() -> list[AdminHabitOut]:
        """Return every habit, including archived ones."""
        return [AdminHabitOut.of(habit) for habit in admin.habits()]

    @private.post("/habits", status_code=201)
    def add_habit(body: HabitIn) -> AdminHabitOut:
        return AdminHabitOut.of(
            admin.add_habit(
                body.name,
                body.icon,
                body.owner_id,
                body.schedule_in(),
                body.goal_in(),
                body.time_of_day,
                body.cue,
                body.small_step,
            )
        )

    @private.put("/habits/order", status_code=204)
    def order_habits(body: OrderIn) -> None:
        admin.order_habits(body.ids)

    @private.put("/habits/{habit_id}")
    def update_habit(habit_id: int, body: HabitEdit) -> AdminHabitOut:
        """Change a habit. A new schedule or goal applies from today."""
        return AdminHabitOut.of(
            admin.update_habit(
                habit_id,
                body.name,
                body.icon,
                body.schedule_in(),
                body.goal_in(),
                body.time_of_day,
                body.cue,
                body.small_step,
            )
        )

    @private.post("/habits/{habit_id}/archive")
    def archive_habit(habit_id: int) -> AdminHabitOut:
        """Take a habit off the board. Its history is kept."""
        return AdminHabitOut.of(admin.archive_habit(habit_id))

    @private.post("/habits/{habit_id}/restore")
    def restore_habit(habit_id: int) -> AdminHabitOut:
        """Bring back an archived habit. The days in between are not counted as missed."""
        return AdminHabitOut.of(admin.restore_habit(habit_id))

    router = APIRouter()
    router.include_router(public)
    router.include_router(private)
    return router


def add_auth_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(LoginRequiredError)
    def login_required(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"error": "login_required", "message": "log in first"}, 401)

    @app.exception_handler(WrongPasswordError)
    def wrong_password(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"error": "wrong_password", "message": "wrong password"}, 401)

    @app.exception_handler(TooManyAttemptsError)
    def too_many(request: Request, error: TooManyAttemptsError) -> JSONResponse:
        return JSONResponse(
            {"error": "too_many_attempts", "message": str(error)},
            429,
            {"Retry-After": str(error.retry_after)},
        )


def _client(request: Request) -> str:
    return request.client.host if request.client else ""


def _address(request: Request) -> str:
    """Return the admin address for a phone, since a kiosk may use "localhost"."""
    host = request.url.hostname or ""
    if host in ("localhost", "127.0.0.1", "::1"):
        name = socket.gethostname()
        host = name if "." in name else f"{name}.local"
    port = f":{request.url.port}" if request.url.port else ""
    return f"{request.url.scheme}://{host}{port}/admin".lower()
