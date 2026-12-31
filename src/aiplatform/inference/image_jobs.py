"""Local image jobs and image mode (spec 8.2, 8.3 mode I, C7, ``image.generate``; Phase 15.2).

Decision 242. ``image.generate`` queues a job and returns at once; nothing loads for it then.
``ImageSession.run`` drains the queue inside one image-mode window:

1. it starts only when jobs are queued, the pool is in mode L, and ``stop_reason`` (quiet hours,
   no Owner chat waiting, memory pressure below critical, the media drive above its floor, no
   ``end_image_mode`` control record) returns None;
2. it asks the arbiter for mode I, which loads the image engine beside ``fallback`` and EMBED, so
   Owner chat keeps answering on ``fallback`` (``Arbiter.serving_model``); a refused switch
   leaves the jobs queued;
3. before each job it asks ``stop_reason`` again and stops between jobs, never inside one;
4. it always returns the pool to mode L, which the arbiter never refuses.

A job runs at most once: ``start`` moves it ``queued`` to ``running`` in one UPDATE, and a crash
leaves it ``running`` until ``requeue_running`` at the next worker start. Prompts never leave
the Mac; a ``restricted`` request is refused because outputs land on the shared media drive.
The real engine (mflux, FLUX.1-schnell at 4-bit, C7) runs on the Mac; ``MockImageEngine``
stands in until it is installed there.
"""

import json
import re
import secrets
import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from aiplatform.inference.arbiter import Arbiter, Mode, SwitchRefused

SIDES = frozenset({512, 768, 1024})
"""Allowed width and height in pixels (FLUX works in multiples of 64; 1024 keeps it in budget)."""

STEPS_DEFAULT = 4
STEPS_MAX = 8
"""FLUX.1-schnell is distilled for about 4 steps; more only costs time."""

MAX_PROMPT = 1000
"""Characters in a prompt after stripping."""

MAX_QUEUED = 20
"""Jobs that may wait at once; ``enqueue`` refuses the next."""

SEED_MAX = 2**32 - 1

WEEK_S = 7 * 86_400
"""Seconds in a week for the "recently failed" window."""

KEEP_DELETED_S = 30 * 86_400
"""Seconds in 30 days before a deleted row expires."""

DATA_CLASSES = frozenset({"public", "internal"})
"""Classes a prompt may carry; ``restricted`` never reaches the media drive."""

ARG_KEYS = frozenset({"prompt", "width", "height", "steps", "seed", "workspace", "data_class"})
"""The only arguments ``image.generate`` takes."""

STATUSES = ("queued", "running", "done", "failed", "cancelled")

WORKSPACE = re.compile(r"[a-z][a-z0-9_-]{0,31}")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
"""Control characters other than tab and newline."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS image_jobs (
  id TEXT PRIMARY KEY, request_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
  output_path TEXT, error TEXT, created REAL NOT NULL, started REAL, finished REAL,
  deleted REAL
);
CREATE INDEX IF NOT EXISTS image_jobs_status ON image_jobs (status, created);
"""


class ImageError(ValueError):
    """An image request or job change the queue refuses."""


@dataclass(frozen=True)
class ImageRequest:
    """One checked ``image.generate`` request."""

    prompt: str = field(repr=False)
    width: int
    height: int
    steps: int
    seed: int | None
    workspace: str
    data_class: str
    requested_by: str


def _int(args: dict[str, Any], key: str, default: int | None) -> int | None:
    """An integer argument (never a bool), or ``default`` when absent.

    Args:
        args: The tool arguments.
        key: The argument.
        default: The value when ``key`` is absent.

    Returns:
        The integer, or ``default``.

    Raises:
        ImageError: Present but not an integer.
    """
    if key not in args:
        return default
    value = args[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ImageError(f"{key} must be an integer")
    return value


def parse_request(args: dict[str, Any], requested_by: str) -> ImageRequest:
    """Check ``image.generate`` arguments strictly and return the request.

    Args:
        args: The tool arguments.
        requested_by: The requesting account.

    Returns:
        The request, with ``steps`` defaulted and the prompt stripped.

    Raises:
        ImageError: An unknown argument, a missing or empty prompt, a prompt over
            ``MAX_PROMPT`` or with control characters, a side not in ``SIDES``, steps outside
            1 to ``STEPS_MAX``, a seed outside 0 to ``SEED_MAX``, a bad workspace, or a data
            class not in ``DATA_CLASSES``.
    """
    if not isinstance(args, dict):
        raise ImageError("arguments must be an object")
    extra = sorted(str(key) for key in set(args) - ARG_KEYS)
    if extra:
        raise ImageError(f"image.generate cannot carry {extra}")
    prompt = args.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ImageError("prompt must be a non-empty string")
    prompt = prompt.strip()
    if len(prompt) > MAX_PROMPT or CONTROL.search(prompt):
        raise ImageError(f"prompt must be at most {MAX_PROMPT} characters with no control codes")
    width, height = _int(args, "width", 1024), _int(args, "height", 1024)
    if width not in SIDES or height not in SIDES:
        raise ImageError(f"width and height must each be one of {sorted(SIDES)}")
    steps = _int(args, "steps", STEPS_DEFAULT)
    if steps is None or not 1 <= steps <= STEPS_MAX:
        raise ImageError(f"steps must be 1 to {STEPS_MAX}")
    seed = _int(args, "seed", None)
    if seed is not None and not 0 <= seed <= SEED_MAX:
        raise ImageError(f"seed must be 0 to {SEED_MAX}")
    workspace, data_class = args.get("workspace"), args.get("data_class")
    if not isinstance(workspace, str) or not WORKSPACE.fullmatch(workspace):
        raise ImageError("workspace must be a workspace name")
    if data_class not in DATA_CLASSES:
        raise ImageError(f"data_class must be one of {sorted(DATA_CLASSES)}")
    assert width is not None and height is not None
    return ImageRequest(prompt, width, height, steps, seed, workspace, data_class, requested_by)


def request_from_json(text: str) -> ImageRequest:
    """An ``ImageRequest`` from its stored JSON."""
    return ImageRequest(**json.loads(text))


class ImageEngine(Protocol):
    """Renders one request to a PNG at ``out_path`` (mflux on the Mac)."""

    def generate(self, request: ImageRequest, out_path: Path) -> None:
        """Render ``request``; raise on failure."""
        ...


class MockImageEngine:
    """Writes a placeholder file per job; ``fail`` makes the next job raise."""

    def __init__(self) -> None:
        """Start with nothing rendered."""
        self.rendered: list[ImageRequest] = []
        self.fail = False

    def generate(self, request: ImageRequest, out_path: Path) -> None:
        """Write a placeholder for ``request``.

        Args:
            request: The request.
            out_path: Where the PNG goes.

        Raises:
            RuntimeError: ``fail`` was set; it is cleared.
        """
        if self.fail:
            self.fail = False
            raise RuntimeError("the mock engine was told to fail")
        out_path.write_bytes(b"\x89PNG\r\n\x1a\nmock")
        self.rendered.append(request)


class ImageQueue:
    """The job table, over a connection the caller owns (autocommit mode)."""

    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], float]) -> None:
        """Create the table if needed and keep ``conn``."""
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        self.conn = conn
        self.clock = clock

    def enqueue(self, request: ImageRequest) -> str:
        """Queue ``request`` and return its job id (``img_`` and 16 hex characters).

        Args:
            request: A request from ``parse_request``.

        Returns:
            The job id.

        Raises:
            ImageError: ``MAX_QUEUED`` jobs are already waiting.
        """
        waiting = self.conn.execute(
            "SELECT COUNT(*) FROM image_jobs WHERE status = 'queued'"
        ).fetchone()[0]
        if waiting >= MAX_QUEUED:
            raise ImageError(f"{MAX_QUEUED} image jobs are already waiting")
        job_id = f"img_{secrets.token_hex(8)}"
        self.conn.execute(
            "INSERT INTO image_jobs (id, request_json, status, created) VALUES (?, ?, 'queued', ?)",
            (job_id, json.dumps(asdict(request), sort_keys=True), self.clock()),
        )
        return job_id

    # Written by the local agent (g1 to g3) -------------------------------------------------

    def next_queued(self) -> tuple[str, ImageRequest] | None:
        """The oldest queued job (by ``created``, then ``id``), or None when none waits.

        Returns:
            ``(id, request_from_json(row["request_json"]))`` or None.
        """
        row = self.conn.execute(
            "SELECT id, request_json FROM image_jobs "
            "WHERE status = 'queued' ORDER BY created, id LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        return (row["id"], request_from_json(row["request_json"]))

    def start(self, job_id: str) -> None:
        """Move a ``queued`` job to ``running`` with ``started = self.clock()``.

        One ``UPDATE ... WHERE id = ? AND status = 'queued'``; any other row count refuses.

        Args:
            job_id: The job.

        Raises:
            ImageError: No queued job has this id.
        """
        cursor = self.conn.execute(
            "UPDATE image_jobs SET status = 'running', started = ? "
            "WHERE id = ? AND status = 'queued'",
            (self.clock(), job_id),
        )
        if cursor.rowcount != 1:
            raise ImageError("no queued job has that id")

    def finish(self, job_id: str, status: str, *, output_path: str, error: str) -> None:
        """Record how a ``running`` job ended, with ``finished = self.clock()``.

        ``status`` must be ``done`` or ``failed``; ``output_path`` and ``error`` are stored as
        None when empty. One ``UPDATE ... WHERE id = ? AND status = 'running'``.

        Args:
            job_id: The job.
            status: ``done`` or ``failed``.
            output_path: The PNG's path when done, else ``""``.
            error: Why it failed, else ``""``.

        Raises:
            ImageError: Unknown status, or no running job has this id.
        """
        if status not in ("done", "failed"):
            raise ImageError(f"unknown status {status!r}")
        cursor = self.conn.execute(
            "UPDATE image_jobs SET status = ?, output_path = ?, error = ?, finished = ? "
            "WHERE id = ? AND status = 'running'",
            (status, output_path or None, error or None, self.clock(), job_id),
        )
        if cursor.rowcount != 1:
            raise ImageError("no running job has that id")

    def cancel(self, job_id: str) -> bool:
        """Cancel a ``queued`` job (``finished = self.clock()``); False if it is not queued.

        Args:
            job_id: The job.

        Returns:
            True when a queued job was cancelled.
        """
        cursor = self.conn.execute(
            "UPDATE image_jobs SET status = 'cancelled', finished = ? "
            "WHERE id = ? AND status = 'queued'",
            (self.clock(), job_id),
        )
        return cursor.rowcount == 1

    def requeue_running(self) -> int:
        """At worker start, put every ``running`` job back to ``queued`` (``started`` None).

        Returns:
            How many jobs were requeued.
        """
        cursor = self.conn.execute(
            "UPDATE image_jobs SET status = 'queued', started = NULL WHERE status = 'running'"
        )
        return cursor.rowcount

    def jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        """The newest jobs first (by ``created`` then ``id``, both descending), at most ``limit``.

        Each item: ``id``, ``status``, ``width``, ``height``, ``workspace``, ``requested_by``,
        ``output_path``, ``error``, ``created``, ``started``, ``finished``. The prompt is left
        out (it can be private); ``limit`` is clamped to 1 to 200.

        Args:
            limit: Most items to return.

        Returns:
            The job summaries.
        """
        limit = max(1, min(limit, 200))
        rows = self.conn.execute(
            "SELECT id, status, request_json, output_path, error, created, started, finished "
            "FROM image_jobs ORDER BY created DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        result = []
        for row in rows:
            req = request_from_json(row["request_json"])
            result.append(
                {
                    "id": row["id"],
                    "status": row["status"],
                    "width": req.width,
                    "height": req.height,
                    "workspace": req.workspace,
                    "requested_by": req.requested_by,
                    "output_path": row["output_path"],
                    "error": row["error"],
                    "created": row["created"],
                    "started": row["started"],
                    "finished": row["finished"],
                }
            )
        return result

    def library(self, limit: int = 200) -> dict[str, Any]:
        """The picture library with queue, failed, pictures, deleted, total and this_week.

        Each list item has exactly: ``id``, ``status``, ``prompt``, ``width``, ``height``,
        ``seed``, ``requested_by``, ``created``, ``started``, ``finished``, ``deleted``.
        The prompt, sizes, seed and requested_by come from ``request_from_json``.

        Args:
            limit: Maximum rows per list; clamped to 1 to 200.

        Returns:
            A dict with keys ``queue``, ``failed``, ``pictures``, ``deleted``, ``total``,
            ``this_week``.
        """
        limit = max(1, min(limit, 200))
        now = self.clock()
        week_ago = now - WEEK_S

        # queue: running first, then queued by created, id ascending
        rows = self.conn.execute(
            "SELECT id, status, request_json, "
            "created, started, finished, deleted "
            "FROM image_jobs "
            "WHERE status IN ('running', 'queued') "
            "ORDER BY CASE WHEN status = 'running' THEN 0 ELSE 1 END, "
            "created, id"
        ).fetchall()
        queue = []
        for row in rows:
            req = request_from_json(row["request_json"])
            queue.append(
                {
                    "id": row["id"],
                    "status": row["status"],
                    "prompt": req.prompt,
                    "width": req.width,
                    "height": req.height,
                    "seed": req.seed,
                    "requested_by": req.requested_by,
                    "created": row["created"],
                    "started": row["started"],
                    "finished": row["finished"],
                    "deleted": row["deleted"],
                }
            )

        # failed: status failed, not deleted, finished >= now - WEEK_S, newest finished first
        rows = self.conn.execute(
            "SELECT id, status, request_json, "
            "created, started, finished, deleted "
            "FROM image_jobs "
            "WHERE status = 'failed' AND deleted IS NULL AND finished >= ? "
            "ORDER BY finished DESC, id DESC LIMIT ?",
            (week_ago, limit),
        ).fetchall()
        failed = []
        for row in rows:
            req = request_from_json(row["request_json"])
            failed.append(
                {
                    "id": row["id"],
                    "status": row["status"],
                    "prompt": req.prompt,
                    "width": req.width,
                    "height": req.height,
                    "seed": req.seed,
                    "requested_by": req.requested_by,
                    "created": row["created"],
                    "started": row["started"],
                    "finished": row["finished"],
                    "deleted": row["deleted"],
                }
            )

        # pictures: status done, not deleted, newest finished first
        rows = self.conn.execute(
            "SELECT id, status, request_json, "
            "created, started, finished, deleted "
            "FROM image_jobs "
            "WHERE status = 'done' AND deleted IS NULL "
            "ORDER BY finished DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        pictures = []
        for row in rows:
            req = request_from_json(row["request_json"])
            pictures.append(
                {
                    "id": row["id"],
                    "status": row["status"],
                    "prompt": req.prompt,
                    "width": req.width,
                    "height": req.height,
                    "seed": req.seed,
                    "requested_by": req.requested_by,
                    "created": row["created"],
                    "started": row["started"],
                    "finished": row["finished"],
                    "deleted": row["deleted"],
                }
            )

        # deleted: rows with deleted set, newest deleted first
        rows = self.conn.execute(
            "SELECT id, status, request_json, "
            "created, started, finished, deleted "
            "FROM image_jobs "
            "WHERE deleted IS NOT NULL "
            "ORDER BY deleted DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        deleted = []
        for row in rows:
            req = request_from_json(row["request_json"])
            deleted.append(
                {
                    "id": row["id"],
                    "status": row["status"],
                    "prompt": req.prompt,
                    "width": req.width,
                    "height": req.height,
                    "seed": req.seed,
                    "requested_by": req.requested_by,
                    "created": row["created"],
                    "started": row["started"],
                    "finished": row["finished"],
                    "deleted": row["deleted"],
                }
            )

        # total: all done rows that aren't deleted
        total = self.conn.execute(
            "SELECT COUNT(*) FROM image_jobs WHERE status = 'done' AND deleted IS NULL"
        ).fetchone()[0]

        # this_week: done, not deleted, finished >= now - WEEK_S
        this_week = self.conn.execute(
            "SELECT COUNT(*) FROM image_jobs "
            "WHERE status = 'done' AND deleted IS NULL AND finished >= ?",
            (week_ago,),
        ).fetchone()[0]

        return {
            "queue": queue,
            "failed": failed,
            "pictures": pictures,
            "deleted": deleted,
            "total": total,
            "this_week": this_week,
        }

    def delete(self, job_id: str) -> bool:
        """Set deleted to now where id matches, status is done or failed, and deleted IS NULL.

        Args:
            job_id: The job to soft-delete.

        Returns:
            True when a row changed.
        """
        now = self.clock()
        cursor = self.conn.execute(
            "UPDATE image_jobs SET deleted = ? "
            "WHERE id = ? AND status IN ('done', 'failed') AND deleted IS NULL",
            (now, job_id),
        )
        return cursor.rowcount == 1

    def restore(self, job_id: str) -> bool:
        """Set ``deleted`` to NULL where the id matches and deleted IS NOT NULL.

        Args:
            job_id: The job to restore.

        Returns:
            True when a row changed.
        """
        cursor = self.conn.execute(
            "UPDATE image_jobs SET deleted = NULL WHERE id = ? AND deleted IS NOT NULL",
            (job_id,),
        )
        return cursor.rowcount == 1

    def expired(self) -> list[str]:
        """Ids with ``deleted <= now - KEEP_DELETED_S``, oldest first.

        Returns:
            The expired job ids.
        """
        now = self.clock()
        rows = self.conn.execute(
            "SELECT id FROM image_jobs "
            "WHERE deleted IS NOT NULL AND deleted <= ? "
            "ORDER BY deleted, id",
            (now - KEEP_DELETED_S,),
        ).fetchall()
        return [row["id"] for row in rows]

    def forget(self, job_id: str) -> bool:
        """Delete the row where the id matches and ``deleted <= now - KEEP_DELETED_S``.

        Args:
            job_id: The job to permanently forget.

        Returns:
            True when a row went.
        """
        now = self.clock()
        cursor = self.conn.execute(
            "DELETE FROM image_jobs WHERE id = ? AND deleted IS NOT NULL AND deleted <= ?",
            (job_id, now - KEEP_DELETED_S),
        )
        return cursor.rowcount == 1


@dataclass
class RunReport:
    """What one ``ImageSession.run`` did."""

    done: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    stopped: str = ""
    entered_image_mode: bool = False


class ImageSession:
    """Drains the image queue inside one image-mode window; see the module docstring."""

    def __init__(
        self,
        arbiter: Arbiter,
        queue: ImageQueue,
        engine: ImageEngine,
        out_dir: Path,
    ) -> None:
        """Keep the arbiter, queue, engine and the folder outputs go to."""
        self.arbiter = arbiter
        self.queue = queue
        self.engine = engine
        self.out_dir = out_dir

    def run(self, stop_reason: Callable[[], str | None]) -> RunReport:
        """Run queued jobs until the queue is empty or ``stop_reason`` names a reason.

        Args:
            stop_reason: Returns why image work must not start or continue now, or None.

        Returns:
            The report; ``stopped`` is empty when the queue ran dry.
        """
        report = RunReport()
        if self.queue.next_queued() is None:
            return report
        if self.arbiter.mode is not Mode.L:
            report.stopped = f"the pool is busy in mode {self.arbiter.mode}"
            return report
        reason = stop_reason()
        if reason:
            report.stopped = reason
            return report
        try:
            self.arbiter.enter(Mode.I)
        except SwitchRefused as refused:
            report.stopped = str(refused)
            return report
        report.entered_image_mode = True
        try:
            self._drain(report, stop_reason)
        finally:
            self.arbiter.enter(Mode.L)
        return report

    def _drain(self, report: RunReport, stop_reason: Callable[[], str | None]) -> None:
        """Run jobs one at a time, checking ``stop_reason`` before each.

        Args:
            report: Filled in as jobs end.
            stop_reason: As for ``run``.
        """
        seen: set[str] = set()
        while (job := self.queue.next_queued()) is not None:
            if job[0] in seen:
                report.stopped = f"job {job[0]} could not be started"
                return
            seen.add(job[0])
            reason = stop_reason()
            if reason:
                report.stopped = reason
                return
            job_id, request = job
            try:
                self.queue.start(job_id)
            except ImageError:
                continue  # cancelled since it was read; the next read skips it
            out_path = self.out_dir / f"{job_id}.png"
            try:
                self.engine.generate(request, out_path)
            except Exception as exc:  # noqa: BLE001 - any engine failure fails only this job
                self.queue.finish(job_id, "failed", output_path="", error=str(exc)[:500])
                report.failed.append(job_id)
                continue
            self.queue.finish(job_id, "done", output_path=str(out_path), error="")
            report.done.append(job_id)
