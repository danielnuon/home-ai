"""Command line: run the watchdog loop."""

import argparse
import sys
import time
from pathlib import Path

from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.watchdog.control import LaunchctlControl
from aiplatform.watchdog.records import RecordInbox
from aiplatform.watchdog.watchdog import Watchdog, WatchdogParts, load_services


def main(argv: list[str] | None = None) -> int:
    """Tick every ``--interval`` seconds until stopped."""
    parser = argparse.ArgumentParser(prog="aiplatform.watchdog")
    parser.add_argument("--config", type=Path, default=Path("/etc/aiplatform/watchdog.json"))
    parser.add_argument(
        "--status", type=Path, default=Path("/var/aiplatform/run/watchdog-status.json")
    )
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    parser.add_argument("--interval", type=float, default=20.0)
    parser.add_argument("--control-dir", type=Path, default=Path("/var/aiplatform/gate/control"))
    parser.add_argument("--gate-key", type=Path, default=Path("/etc/aiplatform/gate-signing.pub"))
    args = parser.parse_args(argv)
    parts = WatchdogParts(LaunchctlControl(), AuditClient(args.audit_socket), args.status)
    parts.inbox = RecordInbox(
        args.control_dir, args.gate_key, args.status.with_name("watchdog-records-seen.json")
    )
    watchdog = Watchdog(load_services(args.config), parts)
    while True:
        watchdog.tick()
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
