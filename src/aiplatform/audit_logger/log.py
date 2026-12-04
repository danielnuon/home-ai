"""The append-only audit log file (spec 10.10).

Only the root audit logger opens the file for writing. On start it verifies the whole chain and
refuses to append to a broken one, so a tampered log is reported rather than extended.
"""

import hashlib
import os
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.audit_logger.chain import (
    GENESIS,
    Json,
    Verification,
    canonical,
    seal,
    verify_file,
    verify_lines,
)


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


class RepairRefusedError(RuntimeError):
    """The log is not in the one state the desk repair may fix."""


def repair_torn_tail(path: Path, *, clock: Callable[[], str] = utc_now) -> Json:
    """Cut a torn last line off the log and record the cut in the chain (R-47, decision 218).

    A crash mid-write leaves a last line with no newline, and the logger then refuses to start.
    This desk command (root, with the logger stopped) fixes only that state: every finished line
    must verify, and the torn bytes must be the file's tail. The torn bytes are kept beside the
    log as ``<log>.torn-<time>`` (mode 600), the file is cut back to its last newline, and an
    ``audit.repair`` record naming the kept file, with the torn bytes' length and SHA-256 in
    its masked ``detail``, is appended, so the repair is
    itself in the chain and an anchor posted earlier still checks.

    Args:
        path: The log file.
        clock: Gives the record's time and the kept file's name.

    Returns:
        The ``audit.repair`` record.

    Raises:
        RepairRefusedError: The log is missing, verifies already, or is broken some other way.
    """
    if not path.exists():
        raise RepairRefusedError("no log file")
    data = path.read_bytes()
    cut = data.rfind(b"\n") + 1
    torn = data[cut:]
    if not torn:
        raise RepairRefusedError("the last line is complete; nothing to repair")
    finished = verify_lines(data[:cut].splitlines(keepends=True))
    if not finished.ok:
        raise RepairRefusedError(
            f"the chain is broken before the torn line: {finished.error} at line {finished.line}"
        )
    stamp = clock().replace(":", "")
    kept = path.with_name(f"{path.name}.torn-{stamp}")
    fd = os.open(kept, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, torn)
        os.fsync(fd)
    finally:
        os.close(fd)
    with path.open("r+b") as log_file:
        log_file.truncate(cut)
        os.fsync(log_file.fileno())
    log = AuditLog(path, clock=clock)
    try:
        return log.append(
            "audit_logger",
            {
                "event": "audit.repair",
                "component": "audit_logger",
                "actor": "desk",
                "target": kept.name,
                "result": "torn_tail_cut",
                "detail": f"{len(torn)} bytes, sha256 {hashlib.sha256(torn).hexdigest()}",
            },
        )
    finally:
        log.close()
