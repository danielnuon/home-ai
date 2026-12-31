"""Image job endpoints for the model worker (spec 8.2, 8.3).

The ``ImageDesk`` exposes token-protected HTTP endpoints for submitting, listing, and
cancelling image jobs. It owns an ``ImageQueue`` over a SQLite file and requeues any
``running`` jobs at startup.
"""

import os
import re
import secrets
import shutil
import sqlite3
import stat
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aiplatform.inference.image_jobs import (
    SEED_MAX,
    ImageError,
    ImageQueue,
    parse_request,
)

_REQUESTER_RE = re.compile(r"^[a-z0-9_-]{1,64}$")

#: Maximum allowed picture file size (32 MiB).
MAX_PICTURE = 32 * 1024 * 1024

#: PNG magic bytes.
PNG = b"\x89PNG\r\n\x1a\n"

_JOB_ID = re.compile(r"img_[0-9a-f]{16}")


class ImageDesk:
    """Token-protected image job endpoints backed by an ``ImageQueue``."""

    def __init__(self, db: Path, clock: Callable[[], float], out_dir: Path | None = None) -> None:
        """Open the SQLite database and build the queue.

        Args:
            db: Path to the SQLite database file.
            clock: A zero-argument callable returning the current time.
            out_dir: Directory where picture files are stored.
        """
        self._conn = sqlite3.connect(str(db), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._queue = ImageQueue(self._conn, clock)
        self._queue.requeue_running()
        self._lock = threading.Lock()
        self._out_dir = out_dir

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
            if "seed" not in args:
                args = args | {"seed": secrets.randbelow(SEED_MAX + 1)}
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

    def _is_valid_png_name(self, name: str) -> bool:
        """Check if *name* (without .png) is a valid job id."""
        return name.endswith(".png") and _JOB_ID.fullmatch(name[:-4]) is not None

    def _compute_usage(self) -> tuple[int, int | None]:
        """The bytes our pictures take and the bytes left on their drive.

        The folder may not exist before the first picture, and a drive can be away: then nothing
        is counted and the free space is unknown.

        Returns:
            A tuple of (used_bytes, free_bytes).
        """
        if self._out_dir is None:
            return 0, None
        used = 0
        try:
            for entry in self._out_dir.iterdir():
                if self._is_valid_png_name(entry.name):
                    info = entry.lstat()
                    used += info.st_size if stat.S_ISREG(info.st_mode) else 0
            return used, shutil.disk_usage(self._out_dir).free
        except OSError:
            return used, None

    def _expire_and_forget(self) -> None:
        """Remove expired picture files and their rows."""
        if self._out_dir is None:
            return
        for eid in self._queue.expired():
            try:
                (self._out_dir / f"{eid}.png").unlink(missing_ok=True)
            except OSError:
                pass
            else:
                self._queue.forget(eid)

    def library(self) -> dict[str, Any]:
        """Return the picture library with usage info.

        Returns:
            ``self._queue.library()`` augmented with ``used_bytes`` and ``free_bytes``.
        """
        with self._lock:
            self._expire_and_forget()
            result = self._queue.library()
            used_bytes, free_bytes = self._compute_usage()
            result["used_bytes"] = used_bytes
            result["free_bytes"] = free_bytes
            return result

    def _check_job(self, job_id: str) -> Path:
        """Look up a done, undeleted job and return its path.

        Raises ImageError if the job is not available.
        """
        if not _JOB_ID.fullmatch(job_id):
            raise ImageError("no such picture")
        if self._out_dir is None:
            raise ImageError("no such picture")
        row = self._conn.execute(
            "SELECT status, deleted FROM image_jobs WHERE id = ?", (job_id,)
        ).fetchone()
        if row is None or row["status"] != "done" or row["deleted"] is not None:
            raise ImageError("no such picture")
        return self._out_dir / f"{job_id}.png"

    def picture(self, job_id: str) -> bytes:
        """Return the PNG bytes for a done, undeleted picture.

        Args:
            job_id: The job id to fetch.

        Returns:
            The PNG file contents.

        Raises:
            ImageError: The picture does not exist or is invalid.
        """
        with self._lock:
            path = self._check_job(job_id)
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except OSError:
                raise ImageError("no such picture") from None
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ImageError("no such picture")
                with os.fdopen(fd, "rb", closefd=False) as file:  # one os.read may stop early
                    data = file.read(MAX_PICTURE + 1)
            except OSError:
                raise ImageError("no such picture") from None
            finally:
                os.close(fd)
            if len(data) > MAX_PICTURE:
                raise ImageError("no such picture")
            if not data.startswith(PNG):
                raise ImageError("no such picture")
            return data

    def delete(self, job_id: str) -> dict[str, Any]:
        """Soft-delete a done or failed job.

        Args:
            job_id: The job id to delete.

        Returns:
            ``{"changed": bool}``.
        """
        with self._lock:
            changed = self._queue.delete(job_id)
            return {"changed": changed}

    def restore(self, job_id: str) -> dict[str, Any]:
        """Restore a previously deleted job.

        Args:
            job_id: The job id to restore.

        Returns:
            ``{"changed": bool}``.
        """
        with self._lock:
            changed = self._queue.restore(job_id)
            return {"changed": changed}
