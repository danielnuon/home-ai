"""`aiapply`: the config applier (root), its desk commands, and the update watcher (Owner).

- `serve`: the applier daemon (LaunchDaemon `com.aiplatform.config-applier`, root).
- `pin-passkeys --rp-id NAME`: copy the gate's passkeys into the pinned file the applier trusts
  for installs. Desk only, with `sudo`; run again after adding a passkey in Brain.
- `status`: print the last install's status.
- `watch`: the update watcher (LaunchAgent `com.aiplatform.release-watcher`, the Owner).
"""

import argparse
import json
import sys
import time
from pathlib import Path

from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.release.applier import (
    Applier,
    ApplierPaths,
    SubprocessShell,
    running_as_root,
    serve,
)
from aiplatform.release.passkeys import PINNED_PATH, read_gate_passkeys, write_pinned
from aiplatform.release.watcher import AVAILABLE_PATH, Watcher, watch

GATE_DB = Path("/var/aiplatform/gate/gate.db")


def _print(text: str) -> None:
    sys.stdout.write(text + "\n")


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and run it."""
    parser = argparse.ArgumentParser(prog="aiapply")
    commands = parser.add_subparsers(dest="command", required=True)
    serve_cmd = commands.add_parser("serve")
    serve_cmd.add_argument("--owner", default="owner")
    pin = commands.add_parser("pin-passkeys")
    pin.add_argument("--rp-id", required=True, help="Brain's tailnet host name")
    pin.add_argument("--db", type=Path, default=GATE_DB)
    commands.add_parser("status")
    watch_cmd = commands.add_parser("watch")
    watch_cmd.add_argument("--repo", type=Path, required=True)
    watch_cmd.add_argument("--interval", type=float, default=900.0)
    watch_cmd.add_argument("--once", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "watch":
        watcher = Watcher(args.repo, Path("/opt/aiplatform"), AVAILABLE_PATH, SubprocessShell())
        if args.once:
            _print(json.dumps(watcher.check(), indent=2))
        else:
            watch(watcher, args.interval)
        return 0
    if args.command == "status":
        path = ApplierPaths().status
        _print(path.read_text() if path.exists() else "No install has run yet.")
        return 0
    if not running_as_root():
        sys.stderr.write("aiapply: run this with sudo, at the desk\n")
        return 1
    if args.command == "pin-passkeys":
        keys = read_gate_passkeys(args.db)
        write_pinned(PINNED_PATH, args.rp_id, keys, time.time())
        labels = (
            ", ".join(k.label for k in keys) or "none yet; add one in Brain, then run this again"
        )
        _print(f"Pinned for installs on {args.rp_id}: {labels}.")
        return 0
    applier = Applier(
        ApplierPaths(owner_repo=Path(f"/Users/{args.owner}/home-ai/repo")),
        SubprocessShell(),
        AuditClient(AUDIT_SOCKET),
        owner=args.owner,
    )
    serve(applier)
    return 0


if __name__ == "__main__":
    sys.exit(main())
