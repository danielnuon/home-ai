"""The router's side of the MLX worker service (spec 5.3, 8.5): `RemoteWorker`.

It serves the router exactly as the in-process `Worker` does: ``run`` sends one call to the
service and returns its records, passing each streamed token to the call's ``on_token`` as it
arrives. Setting the call's ``cancel`` stops the stream on the GPU at its next token: the
client asks the service to cancel, then reads on until the records, so the ledger has the
stopped call too. ``arbiter`` reports the pool from the service's ``/v1/status``, read at most
every few seconds, with the ``models.lock`` the router holds.
"""

import http.client
import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from aiplatform.inference.arbiter import Mode, ModeState
from aiplatform.inference.engine import Token
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.lock import ModelsLock
from aiplatform.inference.service import PORT, call_to_json
from aiplatform.inference.worker import (
    Call,
    ContextTooLong,
    EngineFailed,
    EngineUnavailable,
    NotLoaded,
)

STATUS_TTL_S = 5.0
"""How long a ``/v1/status`` answer is reused."""

ERRORS: dict[str, Callable[[str], Exception]] = {
    "context_too_long": ContextTooLong,
    "not_loaded": NotLoaded,
}


@dataclass
class RemotePool:
    """The pool as the worker service reports it; what the router reads of the arbiter."""

    client: "RemoteWorker"
    lock: ModelsLock
    _status: dict[str, Any] = field(default_factory=dict)
    _read_at: float = -STATUS_TTL_S

    def report(self) -> dict[str, Any]:
        """The service's status, or an empty pool in mode F when it does not answer."""
        if time.monotonic() - self._read_at >= STATUS_TTL_S:
            try:
                self._status = self.client.status()
            except EngineUnavailable:
                self._status = {"mode": "F", "loaded": [], "switches_last_hour": 0}
            self._read_at = time.monotonic()
        return self._status

    @property
    def state(self) -> ModeState:
        """The mode and loaded models."""
        report = self.report()
        return ModeState(Mode(report.get("mode", "F")), set(report.get("loaded", [])))

    @property
    def mode(self) -> Mode:
        """The current mode."""
        return self.state.mode

    def switches_last_hour(self) -> int:
        """Switches into S, I or B in the rolling hour."""
        return int(self.report().get("switches_last_hour", 0))


class RemoteWorker:
    """Runs calls on the MLX worker service over loopback HTTP with its bearer token."""

    name = "mlx-lm"

    def __init__(self, lock: ModelsLock, token: str, port: int = PORT,
                 timeout_s: float = 600.0) -> None:  # fmt: skip
        """Call the service on 127.0.0.1:``port``; ``lock`` is the installed ``models.lock``."""
        self.token = token
        self.port = port
        self.timeout_s = timeout_s
        self.pool = RemotePool(self, lock)

    @property
    def arbiter(self) -> RemotePool:
        """The pool, as the router reads it."""
        return self.pool

    def _connect(self) -> http.client.HTTPConnection:
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout_s)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}

    def status(self) -> dict[str, Any]:
        """The service's ``/v1/status``.

        Returns:
            The pool report.

        Raises:
            EngineUnavailable: The service did not answer, or refused the token.
        """
        conn = self._connect()
        try:
            conn.request("GET", "/v1/status", headers=self._headers())
            response = conn.getresponse()
            body = response.read()
        except OSError as exc:
            raise EngineUnavailable(f"the MLX worker is not answering ({exc})") from exc
        finally:
            conn.close()
        if response.status != 200:
            raise EngineUnavailable(f"the MLX worker answered {response.status}")
        result: dict[str, Any] = json.loads(body)
        return result

    def run(self, call: Call) -> list[CallRecord]:
        """Serve a call on the service; one record per attempt.

        Args:
            call: The call; its ``on_token`` receives tokens as they stream.

        Returns:
            The service's records.

        Raises:
            EngineUnavailable: The service did not answer or broke off.
        """
        conn = self._connect()
        call_id = uuid.uuid4().hex
        try:
            body = json.dumps(call_to_json(call) | {"call_id": call_id}).encode()
            conn.request("POST", "/v1/run", body=body, headers=self._headers())
            response = conn.getresponse()
            if response.status != 200:
                raise EngineUnavailable(f"the MLX worker answered {response.status}")
            return self._read(response, call, call_id)
        except OSError as exc:
            raise EngineUnavailable(f"the MLX worker is not answering ({exc})") from exc
        finally:
            conn.close()

    def _cancel(self, call_id: str) -> None:
        """Ask the service to stop a call; it answers with the records as usual."""
        conn = self._connect()
        try:
            body = json.dumps({"call_id": call_id}).encode()
            conn.request("POST", "/v1/cancel", body=body, headers=self._headers())
            conn.getresponse().read()
        finally:
            conn.close()

    def _read(self, response: http.client.HTTPResponse, call: Call,
              call_id: str) -> list[CallRecord]:  # fmt: skip
        """Read the streamed lines until the records or an error."""
        cancelled = False
        for raw in response:
            line = json.loads(raw)
            if "t" in line:
                if cancelled:
                    continue
                if call.cancel.is_set():
                    cancelled = True
                    self._cancel(call_id)
                    continue
                if call.on_token is not None:
                    call.on_token(Token(line["t"], reasoning=bool(line["r"])), int(line["a"]))
                continue
            if "records" in line:
                return [CallRecord(**r) for r in line["records"]]
            error = ERRORS.get(line.get("error", ""))
            if error is not None:
                raise error(line.get("message", ""))
            raise EngineFailed(line.get("message", "unknown error"))
        raise EngineUnavailable("the MLX worker broke off the answer")
