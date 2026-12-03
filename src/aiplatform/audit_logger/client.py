"""How services write to the audit log (spec 10.10)."""

from pathlib import Path
from typing import Protocol

from aiplatform import ipc
from aiplatform.audit_logger.chain import EVENT_FIELDS, MAX_STRING, Json

DEFAULT_SOCKET = Path("/var/aiplatform/run/audit.sock")


class AuditSink(Protocol):
    """Anything that records audit events."""

    def emit(self, event: Json) -> bool:
        """Record one event; True when it was recorded."""
        ...


def _shorten(value: object) -> object:
    if isinstance(value, str) and len(value) > MAX_STRING:
        return value[: MAX_STRING - 1] + "…"
    if isinstance(value, dict):
        return {k: _shorten(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_shorten(v) for v in value]
    return value


def conform(event: Json) -> Json:
    """Fit an event to the logger's record format so it is not refused for its shape.

    Fields outside `EVENT_FIELDS` move under ``detail`` (merged with a ``detail`` object already
    there), and strings longer than the logger accepts are cut. A service's extra context (a
    refusal reason, a byte count) is kept instead of the whole event being dropped.
    """
    known = {k: v for k, v in event.items() if k in EVENT_FIELDS}
    extra = {k: v for k, v in event.items() if k not in EVENT_FIELDS}
    if extra:
        detail = known.get("detail")
        base = detail if isinstance(detail, dict) else ({} if detail is None else {"note": detail})
        known["detail"] = {**base, **extra}
    return {k: _shorten(v) for k, v in known.items()}


class AuditClient:
    """Sends events to the audit logger's write socket.

    Best effort: a service keeps working when the logger is briefly down (for example during the
    boot sequence, spec 5.2), and the count of events it could not record is kept in
    ``failures`` for its health endpoint.
    """

    def __init__(self, path: Path = DEFAULT_SOCKET) -> None:
        """Write to the socket at ``path``."""
        self.path = path
        self.failures = 0

    def emit(self, event: Json) -> bool:
        """Send one event."""
        try:
            answer = ipc.call(self.path, {"op": "append", "event": conform(event)})
        except OSError:
            answer = {"ok": False}
        if not answer.get("ok"):
            self.failures += 1
            return False
        return True
