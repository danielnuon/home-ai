"""The maintenance lock (spec 12.5): heavy jobs take it one at a time.

It is an exclusive ``flock`` on a file under ``/var/aiplatform/run/``, so a desk command or a
second scheduler sees it too, and the kernel drops it if the holder dies. The holder's job id and
start time are written beside it for the Schedule page; the file lock, not that note, decides.
"""

import fcntl
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import IO


class MaintenanceLock:
    """An exclusive, non-blocking lock with a note of who holds it."""

    def __init__(self, path: Path) -> None:
        """Lock ``path``; the holder note is ``path`` with ``.holder`` added."""
        self.path = path
        self.note = path.with_name(path.name + ".holder")
        self._handle: IO[str] | None = None
        self.holder: str | None = None

    def acquire(self, job_id: str) -> bool:
        """Take the lock for ``job_id`` if it is free; never waits."""
        if self._handle is not None:
            return False
        handle = self.path.open("a+")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            handle.close()
            return False
        self._handle, self.holder = handle, job_id
        note = {"job": job_id, "since": datetime.now(UTC).isoformat(timespec="seconds")}
        temporary = self.note.with_suffix(".tmp")
        temporary.write_text(json.dumps(note))
        os.chmod(temporary, 0o644)
        os.replace(temporary, self.note)
        return True

    def release(self) -> None:
        """Give the lock back. Releasing a lock not held does nothing."""
        if self._handle is None:
            return
        self.note.unlink(missing_ok=True)
        fcntl.flock(self._handle, fcntl.LOCK_UN)
        self._handle.close()
        self._handle, self.holder = None, None

    def held_by(self) -> str | None:
        """The job holding the lock, from this process or another; None when it is free."""
        if self.holder is not None:
            return self.holder
        with self.path.open("a+") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                try:
                    return str(json.loads(self.note.read_text())["job"])
                except (OSError, ValueError, KeyError):
                    return "another process"
            fcntl.flock(handle, fcntl.LOCK_UN)
        return None
