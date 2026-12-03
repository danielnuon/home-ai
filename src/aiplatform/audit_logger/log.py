"""The append-only audit log file (spec 10.10).

Only the root audit logger opens the file for writing. On start it verifies the whole chain and
refuses to append to a broken one, so a tampered log is reported rather than extended.
"""

import os
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.audit_logger.chain import GENESIS, Json, Verification, canonical, seal, verify_file


class ChainBrokenError(RuntimeError):
    """The log on disk does not verify, so the logger will not append to it."""

    def __init__(self, verification: Verification) -> None:
        """Keep the verification result for the alert."""
        super().__init__(f"audit chain broken: {verification.error} at line {verification.line}")
        self.verification = verification


def utc_now() -> str:
    """The current time as UTC ISO 8601 with seconds (spec 23)."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class AuditLog:
    """Appends sealed records to one JSON Lines file, one writer at a time."""

    def __init__(self, path: Path, *, clock: Callable[[], str] = utc_now) -> None:
        """Verify the existing log and open it for appending.

        Args:
            path: The log file; created (mode 600) when missing.
            clock: Gives each record's time.

        Raises:
            ChainBrokenError: The existing log does not verify.
        """
        verification = verify_file(path)
        if not verification.ok:
            raise ChainBrokenError(verification)
        self.path = path
        self._clock = clock
        self._seq = verification.last_seq
        self._prev = verification.last_sha256 or GENESIS
        self._lock = threading.Lock()
        self._fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)

    def append(self, service: str, event: Json) -> Json:
        """Seal an already-checked event as the next record and write it durably."""
        with self._lock:
            body = {
                **event,
                "seq": self._seq + 1,
                "time": self._clock(),
                "service": service,
                "prev_sha256": self._prev,
            }
            record = seal(body)
            os.write(self._fd, canonical(record) + b"\n")
            os.fsync(self._fd)
            self._seq, self._prev = record["seq"], record["sha256"]
            return record

    def anchor(self) -> Json:
        """The latest sequence number and hash, for posting off the Mac (spec 10.10)."""
        with self._lock:
            return {"seq": self._seq, "sha256": self._prev}

    def close(self) -> None:
        """Close the file."""
        os.close(self._fd)


def complete_lines(path: Path) -> Iterator[bytes]:
    """The log's finished lines; a line still being written is skipped."""
    if not path.exists():
        return
    with path.open("rb") as lines:
        yield from (line for line in lines if line.endswith(b"\n"))
