"""Command line: run the egress proxy (user aiegress, spec 5.4)."""

import argparse
import pwd
import sys
from pathlib import Path

from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.egress_proxy.grants import Grants, control_handler
from aiplatform.egress_proxy.proxy import EgressProxy, EgressServer
from aiplatform.ipc import JsonLineServer
from aiplatform.policy import DEFAULT_PATH, load_policy

DEFAULT_CONTROL = Path("/var/aiplatform/egress/control.sock")
ONLY = {"aiegress": frozenset({"lookup"})}
"""The web lookup daemon's account never needs the wide profiles, such as ``research``."""


def main(argv: list[str] | None = None) -> int:
    """Serve until stopped."""
    parser = argparse.ArgumentParser(prog="aiplatform.egress_proxy")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8405)
    parser.add_argument("--control", type=Path, default=DEFAULT_CONTROL)
    parser.add_argument("--policy", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--allow-user", action="append", default=["aitools", "aiegress"])
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    args = parser.parse_args(argv)
    policy = load_policy(args.policy)
    grants = Grants()
    uids = {name: pwd.getpwnam(name).pw_uid for name in args.allow_user}
    handler = control_handler(
        grants,
        frozenset(uids.values()),
        frozenset(policy.network_profiles),
        {uids[name]: profiles for name, profiles in ONLY.items() if name in uids},
    )
    JsonLineServer(args.control, handler, mode=0o660).start_in_thread()
    proxy = EgressProxy(policy=policy, grants=grants, audit=AuditClient(args.audit_socket))
    EgressServer((args.host, args.port), proxy).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
