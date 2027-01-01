"""Builds the FastAPI application: routes, security, error translation, static files and health."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.types import ASGIApp, Receive, Scope, Send

from control_center.backends.errors import (
    BackendError,
    ConflictError,
    NotFoundError,
    RefusedError,
    StepUpRequiredError,
)
from control_center.backends.mock.activity import simulate_activity
from control_center.backends.ops.status import OpsStatus
from control_center.backends.protocols import Backends
from control_center.build import BuildStatus, PageStates, build_status, derive
from control_center.build_export import publish_build
from control_center.config import Config
from control_center.contract.version import API_PREFIX
from control_center.hardware_watch import watch_hardware
from control_center.routes import (
    accounts,
    build_progress,
    finder,
    gate,
    ideas,
    local_queue,
    media,
    memory,
    ops,
    people,
    personal,
    personas,
    records,
    requests,
    session,
    shell,
    speech,
    status,
    updates,
    vault,
    work,
)
from control_center.schedule_watch import watch_schedule
from control_center.security import (
    CsrfChecked,
    OwnerOnly,
    SecurityHeadersMiddleware,
    SessionExpiredError,
    SessionStore,
)
from control_center.wiring import build_mock_backends

log = logging.getLogger(__name__)
VERSION = "0.1.0"

ERROR_STATUS: dict[type[Exception], tuple[int, str]] = {
    NotFoundError: (404, "not_found"),
    StepUpRequiredError: (403, "step_up_required"),
    ConflictError: (409, "conflict"),
    RefusedError: (422, "refused"),
}
"""HTTP status and machine-readable code for each backend error. The front end keys its step-up
prompt on "step_up_required", so that code is part of the API contract."""


class HealthCheck(BaseModel):
    """One named check inside the health answer."""

    name: str
    status: str
    detail: str


class Health(BaseModel):
    """The health contract every platform service answers with (spec 6.2)."""

    status: str
    version: str
    started_at: datetime
    checks: list[HealthCheck]


UPDATES_POLL_SECONDS = 5.0


async def watch_updates(backends: Backends) -> None:
    """Publish `changed` when the update files (decision 225) or the queue's export change."""
    last = backends.releases.fingerprint()
    last_queue = backends.local_queue.fingerprint()
    while True:
        await asyncio.sleep(UPDATES_POLL_SECONDS)
        now = backends.releases.fingerprint()
        if now != last:
            last = now
            backends.bus.changed("updates")
        queue = backends.local_queue.fingerprint()
        if queue != last_queue:  # the Local agents page (decision 230)
            last_queue = queue
            backends.bus.changed("local-queue", "today")


VAULT_POLL_SECONDS = 3.0


async def watch_vault(backends: Backends) -> None:
    """Poll the vault fingerprint and emit bus events on changes."""
    last = await asyncio.to_thread(backends.vault.fingerprint)
    while True:
        await asyncio.sleep(VAULT_POLL_SECONDS)
        now = await asyncio.to_thread(backends.vault.fingerprint)
        if now != last:
            last = now
            backends.bus.changed("areas", "notes", "vault-today", "vault-recent")


def export_page_states(config: Config, states: PageStates) -> None:
    """Write the page states for the release check; a failure is logged and Brain still starts."""
    if config.data != "live" or config.build_export is None:
        return
    try:
        publish_build(config.build_export, config.build_commit_file, build_status(True, states))
    except (OSError, ValueError) as exc:
        # An old file could vouch for pages this start did not check, so it goes too.
        log.warning("page state export failed: %s", type(exc).__name__)
        with suppress(OSError):
            config.build_export.unlink(missing_ok=True)


def _start_hardware(backends: Backends, tasks: list[asyncio.Task[None]]) -> None:
    """Start hardware watching on the bus if the status supports it."""
    if not isinstance(backends.status, OpsStatus):
        return
    read = getattr(backends.status, "hardware_stamp", None)
    if not callable(read):
        return
    tasks.append(asyncio.create_task(watch_hardware(read, backends.bus.changed)))


def create_app(config: Config) -> FastAPI:
    """Assemble Brain for `config`, with its backends and the activity simulator."""
    gate_socket = config.gate_socket if config.backends == "gate" else None
    live = config.data == "live"
    ops_socket = config.ops_socket if config.ops == "socket" else None
    backends, world = build_mock_backends(
        gate_socket,
        config.engine,
        live=live,
        ops_socket=ops_socket,
        engine_dir=config.engine_dir,
        queue_export=config.queue_export,
        vault_socket=config.vault_socket,
    )
    # Page states follow the backends this Brain actually runs on (decision 250).
    states = derive(backends)
    started_at = datetime.now(UTC)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # Nothing is simulated on the installed Brain (decision 222); updates are watched there.
        export_page_states(config, states)
        tasks: list[asyncio.Task[None]] = []
        try:
            if live:
                tasks.append(asyncio.create_task(watch_updates(backends)))
                tasks.append(asyncio.create_task(watch_vault(backends)))
                schedule = watch_schedule(backends.engine.schedule, backends.bus.changed)
                tasks.append(asyncio.create_task(schedule))
                _start_hardware(backends, tasks)
            else:
                tasks.append(asyncio.create_task(simulate_activity(world)))
            yield
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                with suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(
        title="Brain",
        version=VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.config = config
    app.state.backends = backends
    app.state.sessions = SessionStore()
    app.state.page_states = states
    if live:
        app.add_middleware(NotBuiltMiddleware, states=states)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_exception_handler(BackendError, _backend_error)
    app.add_exception_handler(RequestValidationError, _bad_request)
    app.add_exception_handler(SessionExpiredError, _session_expired)

    api = APIRouter(prefix=API_PREFIX, dependencies=[OwnerOnly, CsrfChecked])
    for module in (
        session,
        gate,
        people,
        work,
        personal,
        records,
        requests,
        memory,
        status,
        shell,
        ops,
        accounts,
        updates,
        local_queue,
        build_progress,
        vault,
        personas,
        ideas,
        media,
        finder,
        speech,
    ):
        api.include_router(module.router)
    api.add_api_route(
        "/build",
        lambda: build_status(live, states),
        methods=["GET"],
        response_model=BuildStatus,
    )
    app.include_router(api)

    @app.get("/health", include_in_schema=False)
    def health() -> Health:
        return Health(
            status="ok",
            version=VERSION,
            started_at=started_at,
            checks=[HealthCheck(name="backends", status="ok", detail=config.data)],
        )

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> dict[str, int]:
        return {"events_published": backends.bus.last_id}

    _serve_front_end(app, config.web_dist)
    return app


async def _bad_request(_: Request, error: Exception) -> JSONResponse:
    """Say which field is wrong without sending it back: it can be the Owner's voice or words."""
    problems = error.errors() if isinstance(error, RequestValidationError) else []
    detail = [{key: p[key] for key in ("type", "loc", "msg")} for p in problems]
    return JSONResponse(status_code=422, content={"detail": detail})


async def _backend_error(_: Request, error: Exception) -> JSONResponse:
    """Turn a backend refusal into JSON the front end shows as is."""
    status_code, code = ERROR_STATUS.get(type(error), (400, "error"))
    reason = error.reason if isinstance(error, BackendError) else "Something went wrong."
    return JSONResponse(status_code=status_code, content={"error": code, "reason": reason})


async def _session_expired(_: Request, error: Exception) -> JSONResponse:
    """Tell the front end to open a new session; it retries the write once."""
    return JSONResponse(
        status_code=403, content={"error": "session_expired", "reason": SessionExpiredError.reason}
    )


def _serve_front_end(app: FastAPI, dist: Path) -> None:
    """Serve the built single-page app, sending every unknown path to `index.html`.

    Every view has its own URL (spec 7.15, "no dead ends"), so a reload on `/decisions` must
    return the app, not a 404. Missing `dist` is fine in development, where Vite serves the app.
    """
    index = dist / "index.html"
    if not index.exists():
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def front_end(path: str) -> FileResponse:
        candidate = (dist / path).resolve()
        # Only files directly inside dist (icons, manifest, service worker) are served by name;
        # resolve() plus the parent check stops "../" from reaching anything outside it.
        if path and candidate.parent == dist.resolve() and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


class NotBuiltMiddleware:
    """On the installed Brain, an unbuilt page's API answers 404 `not_built` (decision 222)."""

    def __init__(self, app: ASGIApp, *, states: PageStates) -> None:
        """Wrap `app`; `states` says which pages and routes are not built (decision 250)."""
        self.app = app
        self.states = states

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Refuse a request for an unbuilt page or held route; pass everything else on."""
        path = scope.get("path", "") if scope["type"] == "http" else ""
        reason = (
            self.states.refusal(scope.get("method", "GET"), path.removeprefix(API_PREFIX))
            if path.startswith(API_PREFIX)
            else None
        )
        if reason is None:
            await self.app(scope, receive, send)
            return
        response = JSONResponse(
            status_code=404,
            content={
                "error": "not_built",
                "reason": reason,
            },
        )
        await response(scope, receive, send)
