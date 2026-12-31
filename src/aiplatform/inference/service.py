"""The MLX worker service: the arbiter, worker and engine in the Owner's session (5.3, 8.5).

MLX needs the Metal GPU, which only a process in the Owner's logged-in session can see, so the
worker runs as the ``com.aiplatform.mlx-worker`` LaunchAgent and listens on 127.0.0.1:8402 only
(5.3 table). Every request but ``/health`` must carry the bearer token the installer wrote for
the worker and its one caller, the router; the token is compared in constant time.

``POST /v1/run`` takes one worker call as JSON and answers with JSON lines: one ``{"t", "r",
"a"}`` line per token (text, thinking or not, attempt), then ``{"records": [...]}``, or
``{"error", "message"}``. ``POST /v1/cancel`` with the call's ``call_id`` stops it at its next
token, which is how the Owner's Stop reaches the GPU; the records still follow, with stop reason
``cancelled``, so the ledger misses no call. A dropped connection cancels the call too.
``GET /v1/status`` reports the pool for the router and Brain. ``POST /v1/mode`` opens the nightly
review window for some minutes, or closes it. Only the task queue calls it, with the token it
already holds; the coding sandbox never has that token.

``GET /v1/images``, ``GET /v1/images/library``, ``GET /v1/images/file/<id>``,
``POST /v1/images``, ``POST /v1/images/cancel``, ``POST /v1/images/delete`` and
``POST /v1/images/restore`` serve image jobs
when an ``ImageDesk`` is configured.
"""

import argparse
import contextlib
import hmac
import json
import logging
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from aiplatform.inference import lock as lockfile
from aiplatform.inference.arbiter import Arbiter, ArbiterSettings, Mode, SwitchRefused
from aiplatform.inference.engine import Engine, Token
from aiplatform.inference.families import Family
from aiplatform.inference.first_word import DEFAULT_PATH, FirstWord, append
from aiplatform.inference.image_jobs import ImageError
from aiplatform.inference.image_service import ImageDesk
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.mlx_engine import MlxLmEngine
from aiplatform.inference.worker import (
    LOCAL_CONCURRENCY_LIMIT,
    Call,
    ContextTooLong,
    NotLoaded,
    Priority,
    Worker,
)

PORT = 8402
"""The worker's port (5.3 table): loopback only, the router its only caller."""

MAX_BODY = 4 * 1024 * 1024
"""The largest request body accepted; a lead prompt is far smaller."""

MAX_WINDOW_MINUTES = 360
"""The longest review window anyone may ask for."""

RETRY_CLOSE_S = 60.0
"""Wait before the worker tries again to close a window that did not close."""

log = logging.getLogger("aiplatform.mlx-worker")


def call_from_json(body: dict[str, Any]) -> Call:
    """A worker call from its JSON form; unknown or missing fields are refused.

    Args:
        body: The request object.

    Returns:
        The call, without a token sink or cancel event (the handler adds them).

    Raises:
        ValueError: A field is missing or has the wrong type.
    """
    try:
        call = Call(
            family=Family(body["family"]),
            role=str(body["role"]),
            prompt_tokens=int(body["prompt_tokens"]),
            cached_tokens=int(body.get("cached_tokens", 0)),
            priority=Priority(int(body.get("priority", Priority.INTERACTIVE))),
            think=bool(body.get("think", False)),
            reasoning_budget=body.get("reasoning_budget"),
            task_id=body.get("task_id"),
            seed=int(body.get("seed", 0)),
            model=str(body.get("model", "")),
            messages=tuple(_messages(body.get("messages", []))),
            tools=tuple(body.get("tools", [])),
        )
    except (KeyError, TypeError) as exc:
        raise ValueError(f"bad call: {exc}") from exc
    if call.reasoning_budget is not None:
        call.reasoning_budget = int(call.reasoning_budget)
    return call


def call_to_json(call: Call) -> dict[str, Any]:
    """The JSON form of a call, for the client."""
    return {
        "family": str(call.family),
        "role": call.role,
        "prompt_tokens": call.prompt_tokens,
        "cached_tokens": call.cached_tokens,
        "priority": int(call.priority),
        "think": call.think,
        "reasoning_budget": call.reasoning_budget,
        "task_id": call.task_id,
        "seed": call.seed,
        "model": call.model,
        "messages": list(call.messages),
        "tools": list(call.tools),
    }


def _messages(raw: Any) -> list[dict[str, Any]]:
    """Chat messages: a list of objects with a string role."""
    if not isinstance(raw, list) or not all(
        isinstance(m, dict) and isinstance(m.get("role"), str) for m in raw
    ):
        raise ValueError("messages must be a list of {role, content} objects")
    return raw


class WorkerService:
    """The worker behind the HTTP handler; one per process."""

    def __init__(
        self,
        worker: Worker,
        token: str,
        timings: Path | None = None,
        images: ImageDesk | None = None,
    ) -> None:
        """Serve ``worker`` to callers holding ``token``; chat's times go to ``timings``."""
        if len(token) < 32:
            raise ValueError("the worker token must be at least 32 characters")
        self.worker = worker
        self.token = token
        self.timings = timings
        self.images = images
        self.running: dict[str, Call] = {}
        self.guard = threading.Lock()
        self.window_timer: threading.Timer | None = None

    def note_first_word(self, call: Call, timer: FirstWord, records: list[CallRecord]) -> None:
        """Write an interactive call's first-word time, when a file was given for it."""
        if self.timings is not None and call.priority is Priority.INTERACTIVE:
            append(self.timings, timer.line(call, records))

    def open_window(self, minutes: object) -> None:
        """Load the reviewer model for at most ``minutes``.

        Args:
            minutes: A whole number from 1 to ``MAX_WINDOW_MINUTES``.

        Raises:
            ValueError: ``minutes`` is anything else.
            SwitchRefused: The pool is not in mode L, or a call is running.
        """
        if type(minutes) is not int or not 1 <= minutes <= MAX_WINDOW_MINUTES:
            raise ValueError(f"minutes must be a whole number from 1 to {MAX_WINDOW_MINUTES}")
        if self.worker.arbiter.mode is not Mode.L:
            raise SwitchRefused("a window opens only from mode L")
        self.worker.switch(Mode.S, Family.REVIEW)
        self._arm(minutes * 60)

    def close_window(self) -> None:
        """Bring the normal model back; does nothing when no window is open.

        A window that does not close is tried again after ``RETRY_CLOSE_S``, and the error is
        raised.
        """
        if self.worker.arbiter.mode is not Mode.S:
            return
        try:
            self.worker.switch(Mode.L)
        except Exception:
            log.exception("the review window did not close")
            self._arm(RETRY_CLOSE_S)
            raise

    def _arm(self, seconds: float) -> None:
        """Close the window after ``seconds``, in place of any earlier deadline."""
        timer = threading.Timer(seconds, self._deadline)
        timer.daemon = True
        with self.guard:
            if self.window_timer is not None:
                self.window_timer.cancel()
            self.window_timer = timer
        timer.start()

    def _deadline(self) -> None:
        """Close the window from the timer's thread."""
        with contextlib.suppress(Exception):  # logged and tried again by close_window
            self.close_window()

    def cancel(self, call_id: str) -> bool:
        """Stop a running call at its next token; whether it was running."""
        with self.guard:
            call = self.running.get(call_id)
        if call is None:
            return False
        call.cancel.set()
        return True

    def authorized(self, header: str | None) -> bool:
        """Whether an ``Authorization`` header carries the token."""
        given = (header or "").removeprefix("Bearer ").strip()
        return hmac.compare_digest(given.encode(), self.token.encode())

    def status(self) -> dict[str, Any]:
        """The pool as the router and Brain read it."""
        arbiter = self.worker.arbiter
        return {
            "mode": arbiter.mode.value,
            "loaded": sorted(arbiter.state.loaded),
            "switches_last_hour": arbiter.switches_last_hour(),
            "engine": self.worker.engine.name,
            "plan": arbiter.lock.plan.cdr_id,
        }


class _Handler(BaseHTTPRequestHandler):
    server: "_Server"
    protocol_version = "HTTP/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # the base class's name
        log.info("%s %s", self.address_string(), format % args)

    def _json(self, code: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        """``/health`` for anyone on loopback; ``/v1/status`` and ``/v1/images`` with the token."""
        service = self.server.service
        if self.path == "/health":
            self._json(200, {"ok": True})
        elif not service.authorized(self.headers.get("Authorization")):
            self._json(401, {"error": "unauthorized"})
        elif self.path == "/v1/status":
            self._json(200, service.status())
        elif self.path == "/v1/images" or self.path.startswith("/v1/images/"):
            self._images_get(service)
        else:
            self._json(404, {"error": "not_found"})

    def _images_get(self, service: WorkerService) -> None:
        """Serve ``GET /v1/images``, ``/v1/images/library`` and ``/v1/images/file/<id>``."""
        if service.images is None:
            self._json(404, {"error": "not_found"})
            return
        if self.path == "/v1/images":
            try:
                self._json(200, service.images.listing())
            except ImageError as exc:
                self._json(400, {"error": "bad_request", "message": str(exc)})
        elif self.path == "/v1/images/library":
            try:
                self._json(200, service.images.library())
            except ImageError as exc:
                self._json(400, {"error": "bad_request", "message": str(exc)})
        elif self.path.startswith("/v1/images/file/"):
            job_id = self.path[len("/v1/images/file/") :]
            try:
                data = service.images.picture(job_id)
            except ImageError:
                self._json(404, {"error": "not_found"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)
        else:
            self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        """``/v1/run``: one call, streamed back as JSON lines."""
        service = self.server.service
        if not service.authorized(self.headers.get("Authorization")):
            self._json(401, {"error": "unauthorized"})
            return
        if self.path == "/v1/images":
            self._handle_images(service)
            return
        if self.path == "/v1/images/cancel":
            self._handle_images_change(service, "cancel")
            return
        if self.path == "/v1/images/delete":
            self._handle_images_change(service, "delete")
            return
        if self.path == "/v1/images/restore":
            self._handle_images_change(service, "restore")
            return
        if self.path not in ("/v1/run", "/v1/cancel", "/v1/mode"):
            self._json(404, {"error": "not_found"})
            return
        self._handle_run(service)

    def _handle_images(self, service: WorkerService) -> None:
        """Serve ``POST /v1/images``: submit a new image job."""
        if service.images is None:
            self._json(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_BODY:
            self._json(413, {"error": "bad_request", "message": "body missing or too large"})
            return
        try:
            body = json.loads(self.rfile.read(length))
        except (ValueError, AttributeError) as exc:
            self._json(400, {"error": "bad_request", "message": str(exc)})
            return
        try:
            self._json(200, service.images.submit(body))
        except ImageError as exc:
            self._json(400, {"error": "bad_request", "message": str(exc)})

    def _handle_images_change(self, service: WorkerService, change: str) -> None:
        """Serve ``POST /v1/images/cancel``, ``/delete`` and ``/restore``."""
        if service.images is None:
            self._json(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_BODY:
            self._json(413, {"error": "bad_request", "message": "body missing or too large"})
            return
        try:
            body = json.loads(self.rfile.read(length))
        except (ValueError, AttributeError) as exc:
            self._json(400, {"error": "bad_request", "message": str(exc)})
            return
        if not isinstance(body, dict):
            self._json(400, {"error": "bad_request", "message": "body must be an object"})
            return
        job_id = str(body.get("id", ""))
        ops = {
            "cancel": service.images.cancel,
            "delete": service.images.delete,
            "restore": service.images.restore,
        }
        try:
            self._json(200, ops[change](job_id))
        except ImageError as exc:
            self._json(400, {"error": "bad_request", "message": str(exc)})

    def _handle_run(self, service: WorkerService) -> None:
        """Serve ``/v1/run``, ``/v1/cancel`` and ``/v1/mode``."""
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_BODY:
            self._json(413, {"error": "bad_request", "message": "body missing or too large"})
            return
        try:
            body = json.loads(self.rfile.read(length))
            call_id = str(body.get("call_id", ""))
            if self.path != "/v1/run":
                self._control(body, call_id)
                return
            call = call_from_json(body)
        except (ValueError, AttributeError) as exc:
            self._json(400, {"error": "bad_request", "message": str(exc)})
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        with service.guard:
            if call_id:
                service.running[call_id] = call
        payload: dict[str, Any] | None = None
        try:
            payload = self._run(service, call)
        finally:
            with service.guard:
                if service.running.get(call_id) is call:
                    service.running.pop(call_id, None)
            if payload is not None:
                self._line(payload, call)

    def _control(self, body: dict[str, Any], call_id: str) -> None:
        """Answer ``/v1/cancel`` and ``/v1/mode``; a bad mode request raises ``ValueError``."""
        service = self.server.service
        if self.path == "/v1/cancel":
            self._json(200, {"cancelled": service.cancel(call_id)})
            return
        opens = body.keys() == {"mode", "family", "minutes"}
        opens = opens and (body["mode"], body["family"]) == ("S", "REVIEW")
        if not opens and body != {"mode": "L"}:
            raise ValueError("a mode request opens the review window or closes it")
        try:
            if opens:
                service.open_window(body["minutes"])
            else:
                service.close_window()
        except ValueError:
            raise
        except SwitchRefused as exc:
            self._json(409, {"error": "refused", "message": str(exc)})
        except Exception as exc:  # a model did not load; the worker lives on
            log.exception("mode switch failed")
            self._json(500, {"error": "engine_error", "message": type(exc).__name__})
        else:
            self._json(200, service.status())

    def _line(self, body: dict[str, Any], call: Call) -> None:
        """Send one line; a closed connection cancels the call."""
        try:
            self.wfile.write(json.dumps(body).encode() + b"\n")
            self.wfile.flush()
        except OSError:
            call.cancel.set()

    def _run(self, service: WorkerService, call: Call) -> dict[str, Any]:
        timer = FirstWord()
        records: list[CallRecord] = []

        def sink(token: Token, attempt: int) -> None:
            timer.token(token)
            self._line({"t": token.text, "r": token.reasoning, "a": attempt}, call)

        call.on_token = sink
        try:
            records = service.worker.run(call)
        except ContextTooLong as exc:
            return {"error": "context_too_long", "message": str(exc)}
        except NotLoaded as exc:
            return {"error": "not_loaded", "message": str(exc)}
        except Exception as exc:  # the engine failed; the caller hears it, the worker lives on
            log.exception("call failed")
            message = f"{type(exc).__name__}: {exc}"[:300]
            return {"error": "engine_error", "message": message}
        else:
            return {"records": [asdict(r) for r in records]}
        finally:
            service.note_first_word(call, timer, records)


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], service: WorkerService) -> None:
        super().__init__(address, _Handler)
        self.service = service


def serve(service: WorkerService, port: int = PORT) -> ThreadingHTTPServer:
    """Start serving on 127.0.0.1:``port`` in a background thread and return the server."""
    server = _Server(("127.0.0.1", port), service)
    threading.Thread(target=server.serve_forever, name="mlx-worker", daemon=True).start()
    return server


def build_worker(
    lock: lockfile.ModelsLock, engine: Engine, batch_streams: int | None = None
) -> Worker:
    """The arbiter in mode L on ``engine``, and the worker over it.

    ``streams`` overrides the plan's batch stream count (R-64).
    """
    count = batch_streams if batch_streams is not None else lock.plan.batch_streams
    if type(count) is not int or not (1 <= count <= LOCAL_CONCURRENCY_LIMIT):
        raise ValueError("batch_streams must be 1 to limits.local_concurrency")
    arbiter = Arbiter(lock, engine, ArbiterSettings())
    arbiter.start()
    return Worker(arbiter, batch_streams=count)


def main(argv: list[str] | None = None) -> None:
    """Load the installed lock, start the engine in mode L, and serve until stopped."""
    parser = argparse.ArgumentParser(prog="python -m aiplatform.inference.service")
    parser.add_argument("--lock", type=Path, default=Path("/etc/aiplatform/models.lock"))
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument(
        "--timings", type=Path, default=DEFAULT_PATH, help="append chat's first-word times here"
    )
    parser.add_argument(
        "--batch-decode", action="store_true", help="decode concurrent streams in one batch (R-64)"
    )
    parser.add_argument(
        "--batch-streams",
        type=int,
        default=None,
        help="batch streams at once; default: the lock's plan",
        choices=range(1, LOCAL_CONCURRENCY_LIMIT + 1),
    )
    parser.add_argument(
        "--images-db",
        type=Path,
        default=None,
        help="path to the image jobs database (enables image endpoints)",
    )
    parser.add_argument(
        "--images-dir",
        type=Path,
        default=None,
        help="folder the finished pictures are in",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    lock = lockfile.load(args.lock)
    engine = MlxLmEngine(
        {name: entry.path for name, entry in lock.catalog.items()}, batch=args.batch_decode
    )
    worker = build_worker(lock, engine, args.batch_streams)
    log.info(
        "mode %s, loaded %s, batch decode %s, streams %s",
        worker.arbiter.mode,
        sorted(worker.arbiter.state.loaded),
        args.batch_decode,
        args.batch_streams,
    )
    images = ImageDesk(args.images_db, time.time, args.images_dir) if args.images_db else None
    service = WorkerService(worker, args.token_file.read_text().strip(), args.timings, images)
    _Server(("127.0.0.1", args.port), service).serve_forever()


if __name__ == "__main__":
    main()
