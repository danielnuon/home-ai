"""Command line: run the web lookup daemon (user aiegress, spec v2 section 17.4)."""

import argparse
import pwd
import sys
from datetime import date
from pathlib import Path

from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.ipc import ConnectionLimits, JsonLineServer
from aiplatform.web_lookup import service
from aiplatform.web_lookup.transport import ProxyFetch

LIMITS = ConnectionLimits(idle_timeout=30.0, max_connections=4)


def main(argv: list[str] | None = None) -> int:
    """Serve until stopped. The config is read once, at the start."""
    parser = argparse.ArgumentParser(prog="aiplatform.web_lookup")
    parser.add_argument("--socket", type=Path, default=service.SOCKET)
    parser.add_argument("--config", type=Path, default=service.CONFIG)
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    parser.add_argument("--allow-user", default="aiportal")
    args = parser.parse_args(argv)
    home_place, search_on, town_in_searches = service.load_config(args.config)
    lookups = service.LookupService(
        fetch=ProxyFetch(),
        audit=AuditClient(args.audit_socket),
        callers=frozenset({pwd.getpwnam(args.allow_user).pw_uid}),
        today=date.today,
        home_place=home_place,
        search_on=search_on,
        town_in_searches=town_in_searches,
    )
    JsonLineServer(args.socket, lookups.handle, limits=LIMITS).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
