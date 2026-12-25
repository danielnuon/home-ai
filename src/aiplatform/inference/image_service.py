"""Image job endpoints for the model worker (spec 8.2, 8.3).

The ``ImageDesk`` exposes token-protected HTTP endpoints for submitting, listing, and
cancelling image jobs. It owns an ``ImageQueue`` over a SQLite file and requeues any
``running`` jobs at startup.
"""

import re
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aiplatform.inference.image_jobs import ImageError, ImageQueue, parse_request

_REQUESTER_RE = re.compile(r"^[a-z0-9_-]{1,64}$")


class ImageDesk:
    """Token-protected image job endpoints backed by an ``ImageQueue``."""

    def __init__(self, db: Path, clock: Callable[[], float]) -> None:
        """Open the SQLite database and build the queue.

        Args:
            db: Path to the SQLite database file.
            clock: A zero-argument callable returning the current time.
        """
        self._conn = sqlite3.connect(str(db), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._queue = ImageQueue(self._conn, clock)
        self._queue.requeue_running()
        self._lock = threading.Lock()

    def submit(self, body: dict[str, Any]) -> dict[str, Any]:
        """Submit an image job from ``body`` and return its id.

        Args:
            body: An object with ``args`` (an object) and ``requested_by`` (1-64 chars of
                ``[a-z0-9_-]``).

        Returns:
            ``{"id": ...}`` with the new job id.

        Raises:
            ImageError: The body is malformed or the request is invalid.
        """
        with self._lock:
            if not isinstance(body, dict):
                raise ImageError("body must be an object")
            if set(body.keys()) != {"args", "requested_by"}:
                raise ImageError("body must have exactly ``args`` and ``requested_by``")
            args = body["args"]
            requested_by = body["requested_by"]
            if not isinstance(args, dict):
                raise ImageError("``args`` must be an object")
            if not isinstance(requested_by, str) or not _REQUESTER_RE.fullmatch(requested_by):
                raise ImageError("``requested_by`` must be 1-64 chars of [a-z0-9_-]")
            request = parse_request(args, requested_by)
            job_id = self._queue.enqueue(request)
            return {"id": job_id}

    def listing(self) -> dict[str, Any]:
        """Return the newest jobs with a restricted set of keys.

        Returns:
            ``{"jobs": [...]}`` with each job having only ``id``, ``status``, ``width``,
            ``height``, ``created``, ``started``, and ``finished``.
        """
        with self._lock:
            all_jobs = self._queue.jobs(100)
            result = []
            for job in all_jobs:
                result.append(
                    {
                        "id": job["id"],
                        "status": job["status"],
                        "width": job["width"],
                        "height": job["height"],
                        "created": job["created"],
                        "started": job["started"],
                        "finished": job["finished"],
                    }
                )
            return {"jobs": result}

    def cancel(self, job_id: str) -> dict[str, Any]:
        """Cancel a queued job.

        Args:
            job_id: The job id to cancel.

        Returns:
            ``{"cancelled": bool}``.
        """
        with self._lock:
            cancelled = self._queue.cancel(job_id)
            return {"cancelled": cancelled}
