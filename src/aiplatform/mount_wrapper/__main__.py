"""Command line: ``--volume PATH [--timeout S] [--service NAME] -- COMMAND...``."""

import argparse
import sys
from pathlib import Path

from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.mount_wrapper.wrapper import TIMEOUT_S, Waiter, run


def main(argv: list[str] | None = None) -> int:
    """Wait, then exec the command; exits 2 on a missing command."""
    parser = argparse.ArgumentParser(prog="aiplatform.mount_wrapper")
    parser.add_argument("--volume", type=Path, default=Path("/Volumes/Data"))
    parser.add_argument("--timeout", type=float, default=TIMEOUT_S)
    parser.add_argument("--service", default="unnamed")
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("a command to run is required after --")
    waiter = Waiter(args.volume, AuditClient(args.audit_socket), args.service)
    run(waiter, command, args.timeout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
