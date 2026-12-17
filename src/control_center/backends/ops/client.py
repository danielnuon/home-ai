"""The scheduler daemon's socket, as Brain's user calls it."""

from pathlib import Path
from typing import Any

from aiplatform.ipc import call
from control_center.backends.errors import ConflictError, StepUpRequiredError

DEFAULT_SOCKET = Path("/var/aiplatform/run/ops.sock")


class OpsUnavailableError(ConflictError):
    """The scheduler daemon did not answer."""


class OpsClient:
    """One request per call; a refusal becomes a `ConflictError` with the daemon's words."""

    def __init__(self, path: Path = DEFAULT_SOCKET) -> None:
        """Talk to the daemon at `path`."""
        self.path = path

    def call(self, op: str, *, wait: float = 5.0, **fields: Any) -> Any:
        """Send `op` and return its result.

        Args:
            op: An operation the daemon allows Brain's user.
            wait: Seconds to wait for the connection and the answer.
            **fields: The operation's arguments.

        Returns:
            The daemon's result.

        Raises:
            OpsUnavailableError: The daemon is not running or did not answer.
            ConflictError: The daemon refused, with its reason.
            StepUpRequiredError: The daemon needs the Owner's passkey first.
        """
        try:
            answer = call(self.path, {"op": op, **fields}, timeout=wait)
        except OSError as exc:
            msg = "The scheduler isn't answering. It restarts by itself; try again in a minute."
            raise OpsUnavailableError(msg) from exc
        if not answer.get("ok") and answer.get("error") == "step_up_required":
            raise StepUpRequiredError(str(answer.get("message") or "Confirm with your passkey."))
        if not answer.get("ok"):
            raise ConflictError(str(answer.get("message") or "The scheduler refused that."))
        return answer.get("result")
