"""Command line: run the tool server (user aitools, spec 5.4)."""

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from aiplatform.aivault.client import DEFAULT_SOCKET as VAULT_SOCKET
from aiplatform.aivault.client import AivaultClient
from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.ipc import JsonLineServer
from aiplatform.isolation.paths import DataRoot, choose_data_root
from aiplatform.policy import DEFAULT_PATH, load_policy
from aiplatform.tool_server.containers import (
    ContainerRunner,
    DockerClient,
    DockerError,
    ensure_egress_network,
)
from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.tool_server.lanes import Lanes
from aiplatform.tool_server.records_tools import RecordTools
from aiplatform.tool_server.scratch import ScratchArea
from aiplatform.tool_server.server import EgressTokens, Sessions, ToolHttpServer, ToolServer
from aiplatform.tool_server.vault_tools import VaultTools

DEFAULT_DOCKER = Path("/var/aiplatform/docker/docker.sock")
DEFAULT_EGRESS = Path("/var/aiplatform/egress/control.sock")
DEFAULT_SESSIONS = Path("/var/aiplatform/tools/sessions.sock")


def _identity(fields: dict[str, Any]) -> Identity:
    return Identity(
        agent=str(fields["agent"]),
        profile=str(fields["profile"]),
        workspace=str(fields["workspace"]),
        workspace_class=DataClass[str(fields.get("workspace_class", "INTERNAL")).upper()],
        clearance=DataClass[str(fields.get("clearance", "INTERNAL")).upper()],
        principals=frozenset(fields.get("principals", [])),
        tools=frozenset(fields["tools"]) if "tools" in fields else None,
        branch=str(fields.get("branch", "")),
        task=str(fields.get("task", "")),
        owner=bool(fields.get("owner", False)),
        interactive=bool(fields.get("interactive", False)),
        seen_restricted=bool(fields.get("seen_restricted", False)),
        extra={str(k): str(v) for k, v in dict(fields.get("extra", {})).items()},
    )


def sessions_handler(sessions: Sessions, own_uid: int) -> Any:
    """The session socket: only the tool server's own user (the pipeline engine) registers."""

    def handle(uid: int, request: dict[str, Any]) -> dict[str, Any]:
        if uid != own_uid:
            return {"ok": False, "error": "forbidden"}
        if request.get("op") == "register":
            try:
                return {"ok": True, "token": sessions.register(_identity(request["identity"]))}
            except (KeyError, ValueError) as exc:
                return {"ok": False, "error": f"bad_identity: {exc}"}
        if request.get("op") == "end":
            sessions.end(str(request.get("token", "")))
            return {"ok": True}
        return {"ok": False, "error": "unknown_op"}

    return handle


def main(argv: list[str] | None = None) -> int:
    """Serve until stopped."""
    parser = argparse.ArgumentParser(prog="aiplatform.tool_server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8403)
    parser.add_argument("--policy", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--data-root", type=Path)
    parser.add_argument("--docker-socket", type=Path, default=DEFAULT_DOCKER)
    parser.add_argument("--egress-control", type=Path, default=DEFAULT_EGRESS)
    parser.add_argument("--sessions-socket", type=Path, default=DEFAULT_SESSIONS)
    parser.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    parser.add_argument("--aivault-socket", type=Path, default=VAULT_SOCKET)
    args = parser.parse_args(argv)
    policy = load_policy(args.policy)
    root = DataRoot(args.data_root) if args.data_root else choose_data_root()
    audit = AuditClient(args.audit_socket)
    for name in ScratchArea(root.scratch).sweep():
        audit.emit({"event": "scratch.swept", "folder": name})
    docker = DockerClient(args.docker_socket)
    try:
        if ensure_egress_network(docker):
            audit.emit({"event": "docker.egress_network_created"})
    except (DockerError, OSError) as exc:
        audit.emit({"event": "docker.unavailable_at_start", "reason": str(exc)})
    runner = ContainerRunner(docker, policy, Lanes(policy), on_event=audit.emit)
    tools = ToolServer(
        policy=policy,
        audit=audit,
        runner=runner,
        egress=EgressTokens(args.egress_control),
        records=RecordTools(),
        vault=VaultTools(AivaultClient(args.aivault_socket)),
    )
    sessions = Sessions()
    JsonLineServer(
        args.sessions_socket, sessions_handler(sessions, os.getuid()), mode=0o600
    ).start_in_thread()
    ToolHttpServer((args.host, args.port), tools, sessions).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
