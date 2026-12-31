"""Command line: run the vault service (user aivault, spec v2 7.1).

One socket answers Brain (user aiportal) and the tool server (user aitools); a background thread
re-indexes every class whose files changed. The service has no network: pf drops all of its
outbound traffic, and it reads and writes nothing outside the vault root. A second thread keeps a
local history of the notes.
"""

import argparse
import logging
import pwd
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiplatform.aivault import history
from aiplatform.aivault.service import VIEW_PURPOSE, VaultService
from aiplatform.approval_gate.client import (
    DEFAULT_SOCKET as GATE_SOCKET,
)
from aiplatform.approval_gate.client import (
    GateClient,
    GateRefusedError,
)
from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.ipc import ConnectionLimits, JsonLineServer

DEFAULT_ROOT = Path("/Users/owner/Vault")
DEFAULT_SOCKET = Path("/var/aiplatform/aivault/aivault.sock")
MAX_REQUEST = 256 * 1024
"""Longest request line: a draft is at most 200 kB of text plus JSON escaping."""
LIMITS = ConnectionLimits(idle_timeout=30.0, max_connections=16)
INDEX_EVERY_S = 5.0
HISTORY_EVERY_S = 900.0
"""How often changed notes are saved to the local history."""

log = logging.getLogger("aiplatform.aivault")


def index_forever(service: VaultService, stop: threading.Event, every: float) -> None:
    """Refresh changed classes until ``stop`` is set; a failed pass is logged and retried."""
    while not stop.is_set():
        try:
            service.refresh()
        except Exception:  # one bad pass must not end the indexer
            log.exception("index pass failed")
        stop.wait(every)


def history_forever(
    root: Path,
    stop: threading.Event,
    every: float,
    snap: Callable[[Path, datetime], bool] = history.snapshot,
) -> None:
    """Save the notes' history until ``stop`` is set; a failed pass is logged and retried.

    The same failure in a row is logged once. Only a ``HistoryError`` is logged with its message:
    another error's text can hold a note's path, so its type is all that is logged.

    Args:
        root: The vault root.
        stop: Ends the loop.
        every: Seconds between passes.
        snap: Saves one version of the notes.
    """
    last = ""
    while not stop.is_set():
        try:
            snap(root, datetime.now(UTC))
            last = ""
        except Exception as exc:  # noqa: BLE001 (one bad pass must not end the history)
            text = str(exc) if isinstance(exc, history.HistoryError) else type(exc).__name__
            if text != last:
                log.error("note history failed: %s", text)
            last = text
        stop.wait(every)


def gate_redeemer(gate: GateClient) -> Callable[[str], bool]:
    """Return a redeem function that talks to the approval gate.

    Args:
        gate: The gate client to use for the redeem_view_proof call.

    Returns:
        A callable that accepts a proof string and returns True on success,
        False if the gate refuses or is unreachable.
    """

    def redeem(proof: str) -> bool:
        try:
            gate.call("redeem_view_proof", purpose=VIEW_PURPOSE, proof=proof)
            return True
        except (GateRefusedError, OSError, ValueError):  # a garbled answer is a refusal
            return False

    return redeem


def gate_killed(gate: GateClient) -> Callable[[], bool]:
    """Return a killed-check function that talks to the approval gate.

    Args:
        gate: The gate client to use for the kill_switch call.

    Returns:
        A callable that returns True when the kill switch is active or the
        gate is unreachable (fail closed), False otherwise.
    """

    def killed() -> bool:
        try:
            result: Any = gate.call("kill_switch")
            if isinstance(result, dict):
                return result.get("all") is True
            return False
        except (GateRefusedError, OSError, ValueError):  # fail closed, garbled answers too
            return True

    return killed


def main(argv: list[str] | None = None) -> int:
    """Serve until stopped."""
    parser = argparse.ArgumentParser(prog="aiplatform.aivault")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--socket", type=Path, default=DEFAULT_SOCKET)
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    parser.add_argument("--gate-socket", type=Path, default=GATE_SOCKET)
    parser.add_argument("--brain-user", default="aiportal")
    parser.add_argument("--tools-user", default="aitools")
    parser.add_argument("--jobs-user", default="owner", help="the queue's job runner; '' for none")
    parser.add_argument(
        "--brief-user",
        default="root",
        help="the scheduler that writes the daily brief; '' for none",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    gate = GateClient(args.gate_socket)
    service = VaultService(
        args.root,
        brain_uid=pwd.getpwnam(args.brain_user).pw_uid,
        tools_uid=pwd.getpwnam(args.tools_user).pw_uid,
        jobs_uid=pwd.getpwnam(args.jobs_user).pw_uid if args.jobs_user else None,
        brief_uid=pwd.getpwnam(args.brief_user).pw_uid if args.brief_user else None,
        audit=AuditClient(args.audit_socket).emit,
        redeem_view_proof=gate_redeemer(gate),
        killed=gate_killed(gate),
    )
    stop = threading.Event()
    threading.Thread(target=index_forever, args=(service, stop, INDEX_EVERY_S), daemon=True).start()
    threading.Thread(
        target=history_forever, args=(args.root, stop, HISTORY_EVERY_S), daemon=True
    ).start()
    server = JsonLineServer(
        args.socket, service.handle, mode=0o660, max_line=MAX_REQUEST, limits=LIMITS
    )
    try:
        server.serve_forever()
    finally:
        stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
