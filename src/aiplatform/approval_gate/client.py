"""How Brain, the tool server and the desk CLI ask the gate (spec 6.2)."""

from pathlib import Path
from typing import Any

from aiplatform import ipc

DEFAULT_SOCKET = Path("/var/aiplatform/run/gate/gate.sock")


class GateRefusedError(RuntimeError):
    """The gate said no. `code` is the gate's stable reason; the message is for the Owner."""

    def __init__(self, code: str, message: str) -> None:
        """Keep the gate's code with its message."""
        super().__init__(message)
        self.code = code


class GateClient:
    """One request per call over the gate's socket."""

    def __init__(self, path: Path = DEFAULT_SOCKET) -> None:
        """Talk to the gate at `path`."""
        self.path = path

    def call(self, op: str, **fields: Any) -> Any:
        """Send `op` with `fields` and return the gate's result.

        Args:
            op: The gate operation.
            **fields: Its fields.

        Returns:
            The gate's result.

        Raises:
            GateRefusedError: The gate refused, or could not be reached.
        """
        try:
            answer = ipc.call(self.path, {"op": op, **fields}, timeout=10.0)
        except OSError as error:
            raise GateRefusedError("unreachable", "The approval gate is not answering.") from error
        if not answer.get("ok"):
            code = str(answer.get("error", "unknown"))
            raise GateRefusedError(code, str(answer.get("message", f"The gate refused ({code}).")))
        return answer.get("result")
