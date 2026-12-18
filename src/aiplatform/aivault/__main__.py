"""Command line: run the vault service (user aivault, spec v2 7.1).

One socket answers Brain (user aiportal) and the tool server (user aitools); a background thread
re-indexes every class whose files changed. The service has no network: pf drops all of its
outbound traffic, and it reads and writes nothing outside the vault root.
"""

import argparse
import logging
import pwd
import threading
from pathlib import Path

from aiplatform.aivault.service import VaultService
from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.ipc import ConnectionLimits, JsonLineServer

DEFAULT_ROOT = Path("/Users/owner/Vault")
DEFAULT_SOCKET = Path("/var/aiplatform/aivault/aivault.sock")
MAX_REQUEST = 256 * 1024
"""Longest request line: a draft is at most 200 kB of text plus JSON escaping."""
LIMITS = ConnectionLimits(idle_timeout=30.0, max_connections=16)
INDEX_EVERY_S = 5.0

log = logging.getLogger("aiplatform.aivault")


def index_forever(service: VaultService, stop: threading.Event, every: float) -> None:
    """Refresh changed classes until ``stop`` is set; a failed pass is logged and retried."""
    while not stop.is_set():
        try:
            service.refresh()
        except Exception:  # one bad pass must not end the indexer
            log.exception("index pass failed")
        stop.wait(every)


def main(argv: list[str] | None = None) -> int:
    """Serve until stopped."""
    parser = argparse.ArgumentParser(prog="aiplatform.aivault")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--socket", type=Path, default=DEFAULT_SOCKET)
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    parser.add_argument("--brain-user", default="aiportal")
    parser.add_argument("--tools-user", default="aitools")
    parser.add_argument("--jobs-user", default="owner", help="the queue's job runner; '' for none")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    service = VaultService(
        args.root,
        brain_uid=pwd.getpwnam(args.brain_user).pw_uid,
        tools_uid=pwd.getpwnam(args.tools_user).pw_uid,
        jobs_uid=pwd.getpwnam(args.jobs_user).pw_uid if args.jobs_user else None,
        audit=AuditClient(args.audit_socket).emit,
    )
    stop = threading.Event()
    threading.Thread(target=index_forever, args=(service, stop, INDEX_EVERY_S), daemon=True).start()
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
