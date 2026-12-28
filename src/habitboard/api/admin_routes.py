"""Setup, login and the admin API."""

import socket
from contextlib import suppress
from io import BytesIO
from typing import Any

import segno
from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from habitboard.admin import AdminService
from habitboard.api.admin_models import (
    AdminHabitOut,
    AdminPersonOut,
    BackupsOut,
    HabitEdit,
    HabitIn,
    HouseholdSettings,
    ImageOut,
    ImportOut,
    NameIn,
    PasswordChangeIn,
    PasswordIn,
    PersonIn,
    ScreenEdit,
    SessionOut,
    SetupIn,
    StudiesOut,
)
from habitboard.api.models import ErrorOut, OrderIn, StudyOut
from habitboard.auth import (
    SESSION_LENGTH,
    Auth,
    LoginRequiredError,
    TooManyAttemptsError,
    WrongPasswordError,
    csrf_token,
)
from habitboard.backup import Backups
from habitboard.core.habits import Habit
from habitboard.core.reasons import Topic, find_topic
from habitboard.images import MAX_BYTES, BadImageError
from habitboard.storage.store import NotFoundError
from habitboard.storage.transfer import BadExportError, Export

COOKIE = "habits.session"
"""Starts with the app ID, because apps in a home screen share one address."""
CSRF_HEADER = "Habitboard-CSRF"
MAX_IMPORT_BYTES = 64_000_000

ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorOut, "description": "Not logged in, or the wrong password"},
    404: {"model": ErrorOut, "description": "Not found"},
    409: {"model": ErrorOut, "description": "Not allowed"},
}
EDIT_ERRORS: dict[int | str, dict[str, Any]] = {status: ERRORS[status] for status in (404, 409)}


def is_admin(auth: Auth, request: Request) -> bool:
    """Whether a request comes from someone logged in. Changes also need the CSRF token."""
    token = request.cookies.get(COOKIE)
    if token is None or not auth.is_logged_in(token):
        return False
    if request.method in ("GET", "HEAD"):
        return True
    return request.headers.get(CSRF_HEADER) == csrf_token(token)


def admin_router(admin: AdminService, auth: Auth, backups: Backups | None) -> APIRouter:
    def require_admin(request: Request) -> None:
        if not is_admin(auth, request):
            raise LoginRequiredError

    def set_cookie(request: Request, response: Response, token: str) -> None:
        response.set_cookie(
            COOKIE,
            token,
            max_age=int(SESSION_LENGTH.total_seconds()),
            path=_cookie_path(request),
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

    def find_active(habit_id: int) -> Habit:
        for habit in admin.habits():
            if habit.id == habit_id and habit.archived_on is None:
                return habit
        raise NotFoundError(f"habit {habit_id}")

    public = APIRouter(prefix="/api/v1")
    private = APIRouter(
        prefix="/api/v1/admin",
        tags=["admin"],
        dependencies=[Depends(require_admin)],
        responses=ERRORS,
    )

    @public.get("/session", tags=["login"])
    def get_session(request: Request) -> SessionOut:
        """Say whether setup or a login is needed."""
        return session(request, request.cookies.get(COOKIE))

    @public.get("/setup/qr.svg", tags=["login"], response_class=Response)
    def setup_code(request: Request) -> Response:
        """A QR code of this page's address, to go on with setup on a phone."""
        image = BytesIO()
        code = segno.make_qr(_address(request), error="m")
        code.save(image, kind="svg", xmldecl=False, border=4, light="#fff", omitsize=True)
        return Response(image.getvalue(), media_type="image/svg+xml")

    @public.post("/setup", tags=["login"], status_code=201, responses={409: ERRORS[409]})
    def set_up(body: SetupIn, request: Request, response: Response) -> SessionOut:
        """Create the household and the admin password. Works once, on a new install."""
        people = [person.to_domain() for person in body.people]
        admin.set_up(body.household.to_domain(), body.password, people)
        token = auth.start_session()
        set_cookie(request, response, token)
        return session(request, token)

    @public.post("/session", tags=["login"], responses={401: ERRORS[401], 429: {"model": ErrorOut}})
    def login(body: PasswordIn, request: Request, response: Response) -> SessionOut:
        token = auth.login(body.password, _client(request))
        set_cookie(request, response, token)
        return session(request, token)

    @public.post("/studies", tags=["habits"])
    def studies(body: NameIn) -> StudiesOut:
        """Return the studies to choose from, and which fits a habit's name."""
        return StudiesOut(
            found=find_topic(body.name),
            studies=[study for topic in Topic if (study := StudyOut.of(topic))],
        )

    @public.get("/habits/{habit_id}", tags=["habits"], responses={404: ERRORS[404]})
    def habit(habit_id: int) -> AdminHabitOut:
        """Return everything about a habit on the board, to edit it."""
        return AdminHabitOut.of(find_active(habit_id))

    @public.put("/habits/{habit_id}", tags=["habits"], responses=EDIT_ERRORS)
    def update_habit(habit_id: int, body: HabitEdit) -> AdminHabitOut:
        """Change a habit on the board. A new schedule or goal applies from today."""
        find_active(habit_id)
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
                body.topic,
                body.parent_id,
            )
        )

    @private.delete("/session", status_code=204)
    def logout(request: Request, response: Response) -> None:
        auth.logout(request.cookies[COOKIE])
        response.delete_cookie(COOKIE, path=_cookie_path(request))

    @private.put("/password", responses={429: {"model": ErrorOut}})
    def change_password(body: PasswordChangeIn, request: Request, response: Response) -> SessionOut:
        """Change the password. Every other device is logged out."""
        token = auth.change_password(body.current, body.new, _client(request))
        set_cookie(request, response, token)
        return session(request, token)

    @private.put("/household")
    def save_household(body: HouseholdSettings) -> HouseholdSettings:
        """Change the household. A new week start applies to habits added later."""
        admin.save_household(body.to_domain())
        return body

    @private.get("/backups")
    def backup_status() -> BackupsOut | None:
        """Return how the daily backups are going, or null if this server makes none."""
        return BackupsOut.of(backups) if backups else None

    @private.post("/backups")
    def back_up() -> BackupsOut:
        """Back up now, replacing an earlier backup from today."""
        if backups is None:
            raise NotFoundError("backups")
        with suppress(Exception):  # What went wrong is in `problem`, and in the log.
            backups.run()
        return BackupsOut.of(backups)

    @private.get("/export", response_model=Export)
    def export(response: Response) -> Export:
        """Download the whole household. See docs/export-format.md."""
        data = admin.export()
        name = f"habitboard-{data.exported_at:%Y-%m-%d}.json"
        response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
        response.headers["Cache-Control"] = "no-store"
        return data

    @private.post(
        "/import",
        responses={400: {"model": ErrorOut, "description": "Not a usable export"}},
        openapi_extra={"requestBody": {"content": {"application/json": {}}, "required": True}},
    )
    async def import_export(request: Request) -> ImportOut:
        """Replace the whole household with an export. The admin password stays the same."""
        data = bytearray()
        async for part in request.stream():
            data += part
            if len(data) > MAX_IMPORT_BYTES:
                raise BadExportError("the file is too large")
        new, copy = await run_in_threadpool(admin.replace_with, bytes(data))
        return ImportOut(
            people=len(new.people),
            habits=len(new.habits),
            completions=len(new.completions),
            copy_name=copy,
        )

    @private.get("/people")
    def people() -> list[AdminPersonOut]:
        """Return everyone, including archived people."""
        return [AdminPersonOut.of(person) for person in admin.people()]

    @private.post("/people", status_code=201)
    def add_person(body: PersonIn) -> AdminPersonOut:
        """Add a person. Shared habits apply to them from today."""
        person = body.to_domain()
        return AdminPersonOut.of(admin.add_person(person.name, person.color, person.avatar))

    @private.put("/people/order", status_code=204)
    def order_people(body: OrderIn) -> None:
        admin.order_people(body.ids)

    @private.put("/people/{person_id}")
    def update_person(person_id: int, body: PersonIn) -> AdminPersonOut:
        person = body.to_domain(person_id)
        return AdminPersonOut.of(
            admin.update_person(person_id, person.name, person.color, person.avatar)
        )

    @private.post("/people/{person_id}/archive")
    def archive_person(person_id: int) -> AdminPersonOut:
        """Take a person and their habits off the board. Their history is kept."""
        return AdminPersonOut.of(admin.archive_person(person_id))

    @private.post("/people/{person_id}/restore")
    def restore_person(person_id: int) -> AdminPersonOut:
        """Bring back an archived person. The days in between are not counted as missed."""
        return AdminPersonOut.of(admin.restore_person(person_id))

    @private.post(
        "/images",
        status_code=201,
        responses={400: {"model": ErrorOut, "description": "Not a small PNG"}},
        openapi_extra={"requestBody": {"content": {"image/png": {}}, "required": True}},
    )
    async def add_image(request: Request) -> ImageOut:
        """Upload a PNG for an avatar, at most 512 pixels wide and high. Metadata is removed."""
        data = b""
        async for part in request.stream():
            data += part
            if len(data) > MAX_BYTES:
                raise BadImageError("the picture is too large")
        return ImageOut(id=await run_in_threadpool(admin.add_image, data))

    @private.put("/screens/{screen_id}", status_code=204)
    def update_screen(screen_id: int, body: ScreenEdit) -> None:
        """Change a screen. Its address stays the same."""
        night = body.night.to_night() if body.night else None
        admin.update_screen(screen_id, body.name, body.default_person_id, body.idle_seconds, night)

    @private.delete("/screens/{screen_id}", status_code=204)
    def remove_screen(screen_id: int) -> None:
        """Remove a screen. A device still using it asks which screen it is."""
        admin.remove_screen(screen_id)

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
                body.topic,
                body.parent_id,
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
    @app.exception_handler(BadExportError)
    def bad_export(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"error": "bad_export", "message": str(error)}, 400)

    @app.exception_handler(BadImageError)
    def bad_image(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"error": "bad_image", "message": str(error)}, 400)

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


def _cookie_path(request: Request) -> str:
    """Other apps at the same address do not need to see the login."""
    return f"{request.scope.get('root_path', '')}/"


def _address(request: Request) -> str:
    """Return the admin address for a phone, since a kiosk may use "localhost"."""
    host = request.url.hostname or ""
    if host in ("localhost", "127.0.0.1", "::1"):
        name = socket.gethostname()
        host = name if "." in name else f"{name}.local"
    port = f":{request.url.port}" if request.url.port else ""
    return (
        f"{request.url.scheme}://{host}{port}".lower()
        + f"{request.scope.get('root_path', '')}/admin"
    )
