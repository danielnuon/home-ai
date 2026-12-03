"""Command line: run the broker on its socket."""

import argparse
import sys
from pathlib import Path

from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.ipc import JsonLineServer
from aiplatform.secrets_broker.broker import SecretsBroker
from aiplatform.secrets_broker.client import DEFAULT_SOCKET
from aiplatform.secrets_broker.store import KeychainStore


def main(argv: list[str] | None = None) -> int:
    """Serve until stopped."""
    parser = argparse.ArgumentParser(prog="aiplatform.secrets_broker")
    parser.add_argument("--socket", type=Path, default=DEFAULT_SOCKET)
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    parser.add_argument("--owner-account", default="owner", help="the Owner's macOS account")
    args = parser.parse_args(argv)
    broker = SecretsBroker(
        KeychainStore(), owner_account=args.owner_account, audit=AuditClient(args.audit_socket)
    )
    JsonLineServer(args.socket, broker.handle).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
