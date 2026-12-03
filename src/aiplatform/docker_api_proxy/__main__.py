"""Command line: run the Docker API proxy (an Owner LaunchAgent, spec 5.4)."""

import argparse
import pwd
import sys
from pathlib import Path

from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.docker_api_proxy.proxy import DockerApiProxy, ProxyServer
from aiplatform.isolation.paths import DataRoot, choose_data_root
from aiplatform.policy import DEFAULT_PATH, load_policy

DEFAULT_LISTEN = Path("/var/aiplatform/docker/docker.sock")


def main(argv: list[str] | None = None) -> int:
    """Serve until stopped."""
    parser = argparse.ArgumentParser(prog="aiplatform.docker_api_proxy")
    parser.add_argument("--listen", type=Path, default=DEFAULT_LISTEN)
    parser.add_argument(
        "--upstream", type=Path, default=Path.home() / ".colima/default/docker.sock"
    )
    parser.add_argument("--policy", type=Path, default=DEFAULT_PATH)
    parser.add_argument(
        "--data-root", type=Path, help="default: the drive if present, else internal"
    )
    parser.add_argument("--allow-user", action="append", default=["aitools"])
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    args = parser.parse_args(argv)
    proxy = DockerApiProxy(
        upstream=args.upstream,
        policy=load_policy(args.policy),
        data_root=DataRoot(args.data_root) if args.data_root else choose_data_root(),
        allowed_uids=frozenset(pwd.getpwnam(name).pw_uid for name in args.allow_user),
        audit=AuditClient(args.audit_socket),
    )
    ProxyServer(args.listen, proxy).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
