"""Command line: run the watchdog loop."""

import argparse
import sys
import time
from dataclasses import replace
from pathlib import Path

from aiplatform.approval_gate.client import GateClient
from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.operations.heartbeat import Heartbeat
from aiplatform.operations.mini_macos import sample_host
from aiplatform.operations.monitor import Monitor, MonitorConfig
from aiplatform.operations.sensors import Readings, read_all
from aiplatform.secrets_broker.client import SecretUnavailableError, get_secret
from aiplatform.watchdog.control import LaunchctlControl
from aiplatform.watchdog.records import RecordInbox
from aiplatform.watchdog.watchdog import Watchdog, WatchdogParts, load_services


def _heartbeat_url() -> str | None:
    """The ping URL from the secrets broker (``root.heartbeat_url``, OI-14), once it is set."""
    try:
        return get_secret("root.heartbeat_url")
    except (SecretUnavailableError, OSError):
        return None


def _switch_on(gate: GateClient, key: str) -> bool:
    """A gate switch's value; on when the gate cannot say, so the heartbeat never stops silently."""
    try:
        return str(gate.call("settings").get(key, "on")) == "on"
    except (OSError, RuntimeError, ValueError, AttributeError):
        return True


def _read_host(owner: str, gate_socket: Path, docker_socket: Path) -> Readings:
    """Keep optional Mac statistics separate from safety decisions and incident logs."""
    readings = read_all(owner, gate_socket, docker_socket)
    try:
        sample = sample_host()
    except Exception:  # noqa: BLE001 -- optional sensors must never interrupt watchdog checks
        return readings
    return replace(readings, hardware=sample)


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
    parser.add_argument("--owner", default="owner", help="the Owner's macOS account (12.3)")
    parser.add_argument("--expect-drive", action="store_true", help="a working drive is in use")
    parser.add_argument(
        "--gate-socket", type=Path, default=Path("/var/aiplatform/run/gate/gate.sock")
    )
    parser.add_argument(
        "--docker-socket", type=Path, default=Path("/var/aiplatform/docker/docker.sock")
    )
    args = parser.parse_args(argv)
    parts = WatchdogParts(LaunchctlControl(), AuditClient(args.audit_socket), args.status)
    parts.inbox = RecordInbox(
        args.control_dir, args.gate_key, args.status.with_name("watchdog-records-seen.json")
    )
    audit = parts.audit
    gate = GateClient(args.gate_socket)
    parts.monitor = Monitor(
        audit,
        Heartbeat(_heartbeat_url),
        MonitorConfig(
            expect_drive=args.expect_drive,
            heartbeat_enabled=lambda: _switch_on(gate, "heartbeat.enabled"),
            interval_s=args.interval,
        ),
    )
    parts.readings = lambda: _read_host(args.owner, args.gate_socket, args.docker_socket)
    parts.drills_path = args.status.with_name("degraded-drills.json")
    watchdog = Watchdog(load_services(args.config), parts)
    while True:
        watchdog.tick()
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
