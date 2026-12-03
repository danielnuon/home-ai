"""How services write to the audit log (spec 10.10)."""

from pathlib import Path
from typing import Protocol

from aiplatform import ipc
from aiplatform.audit_logger.chain import Json

DEFAULT_SOCKET = Path("/var/aiplatform/run/audit.sock")


class AuditSink(Protocol):
    """Anything that records audit events."""

    def emit(self, event: Json) -> bool:
        """Record one event; True when it was recorded."""
        ...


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
            answer = ipc.call(self.path, {"op": "append", "event": event})
        except OSError:
            answer = {"ok": False}
        if not answer.get("ok"):
            self.failures += 1
            return False
        return True
