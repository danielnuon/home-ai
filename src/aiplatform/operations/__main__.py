"""Command line for the scheduler daemon.

``serve`` runs it; ``drill`` enters or clears a degraded mode on purpose (Phase 8 exit
criterion), at the desk as root.
"""

import argparse
import json
import os
import pwd
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.approval_gate.client import DEFAULT_SOCKET as GATE_SOCKET
from aiplatform.approval_gate.client import GateClient, GateRefusedError
from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.audit_logger.server import default_paths
from aiplatform.ipc import JsonLineServer
from aiplatform.isolation.paths import choose_data_root
from aiplatform.operations import finance_import_child, prune
from aiplatform.operations.lock import MaintenanceLock
from aiplatform.operations.modes import BY_ID
from aiplatform.operations.runners import BACKUP_STATUS, Paths, built_runners
from aiplatform.operations.schedule import load_schedule
from aiplatform.operations.scheduler import Scheduler
from aiplatform.operations.service import OPS_MAX_LINE, OpsService
from aiplatform.operations.store import OpsStore

RUN = Path("/var/aiplatform/run")
DRILLS = RUN / "degraded-drills.json"
"""Root-owned; the watchdog reads it each tick and enters or clears the drilled modes."""


def view_proof_redeemer(
    gate: GateClient, purpose: str = "restricted_view:finance"
) -> Callable[[str], bool]:
    """Spend a Finance proof at the gate as root; refusals and outages are a no.

    Args:
        gate: The gate's client.
        purpose: ``restricted_view:finance`` or ``restricted_write:finance_import``.

    Returns:
        ``redeem(proof) -> bool``.
    """

    def redeem(proof: str) -> bool:
        try:
            gate.call("redeem_view_proof", purpose=purpose, proof=proof)
        except (GateRefusedError, OSError):
            return False
        return True

    return redeem


def _serve(args: argparse.Namespace) -> int:
    audit = AuditClient(args.audit_socket)
    data_root = choose_data_root().root
    paths = Paths(audit_log=default_paths()[0], data_root=data_root)
    gate = GateClient(args.gate_socket)
    scheduler = Scheduler(
        load_schedule(args.schedule),
        OpsStore(args.db),
        built_runners(paths, gate=gate.call),
        MaintenanceLock(RUN / "maintenance.lock"),
        audit,
    )
    service = OpsService(
        scheduler=scheduler,
        rules=prune.default_rules(data_root),
        watchdog_status=args.watchdog_status,
        backup_status=BACKUP_STATUS,
        callers=frozenset({0, pwd.getpwnam(args.brain_account).pw_uid}),
        gate=gate.call,
        redeem_view_proof=view_proof_redeemer(gate),
        redeem_import_proof=view_proof_redeemer(gate, "restricted_write:finance_import"),
        import_statement=finance_import_child.run_as_store_owner,
    )
    scheduler.conditions = service.conditions
    scheduler.start(datetime.now(UTC))
    JsonLineServer(args.socket, service.handle, max_line=OPS_MAX_LINE).start_in_thread()
    while True:
        service.tick()
        time.sleep(args.interval)


def _drill(args: argparse.Namespace) -> int:
    if args.mode not in BY_ID:
        print(f"unknown mode; one of: {', '.join(BY_ID)}", file=sys.stderr)  # noqa: T201
        return 2
    if os.geteuid() != 0:
        print("run as root: sudo python -m aiplatform.operations drill …", file=sys.stderr)  # noqa: T201
        return 2
    try:
        drills = json.loads(args.drills.read_text())
    except (OSError, ValueError):
        drills = {}
    drills[args.mode] = args.state == "on"
    temporary = args.drills.with_suffix(".tmp")
    temporary.write_text(json.dumps(drills))
    os.chmod(temporary, 0o644)
    os.replace(temporary, args.drills)
    print(f"{args.mode} {args.state}: the watchdog applies it on its next tick")  # noqa: T201
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and run it."""
    parser = argparse.ArgumentParser(prog="aiplatform.operations")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--schedule", type=Path, default=Path("/etc/aiplatform/schedule.yaml"))
    serve.add_argument("--db", type=Path, default=Path("/var/lib/aiplatform/ops.db"))
    serve.add_argument("--socket", type=Path, default=RUN / "ops.sock")
    serve.add_argument("--watchdog-status", type=Path, default=RUN / "watchdog-status.json")
    serve.add_argument("--audit-socket", type=Path, default=AUDIT_SOCKET)
    serve.add_argument("--gate-socket", type=Path, default=GATE_SOCKET)
    serve.add_argument("--brain-account", default="aiportal")
    serve.add_argument("--interval", type=float, default=30.0)
    drill = commands.add_parser("drill")
    drill.add_argument("mode")
    drill.add_argument("state", choices=("on", "off"))
    drill.add_argument("--drills", type=Path, default=DRILLS)
    args = parser.parse_args(argv)
    return _serve(args) if args.command == "serve" else _drill(args)


if __name__ == "__main__":
    sys.exit(main())
