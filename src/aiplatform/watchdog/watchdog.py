"""The watchdog's service loop (spec 12.4).

Each tick reads every watched service's launchd run count. launchd's KeepAlive restarts a
crashed service by itself (spec 5.4), so a rise in the count is a restart, even one the watchdog
did not order; the watchdog also restarts a running service whose health endpoint fails three
checks in a row. Every restart goes to the crash-loop breaker, and when it trips the service is
stopped for good, the stop is persisted in the status file (so a restarted watchdog keeps it
stopped) and an alert is raised.

Phase 1 raises alerts into the audit log and the status file. From Phase 4 the watchdog also
acts on gate-signed control records (`records.py`): a `restart_service` record restarts a watched
service, and on a service the breaker stopped it is the Owner's way to clear the stop. The gate's
alert path arrives with the gate's alert queue (R-49).

From Phase 8 each tick also runs the operations monitor (``aiplatform.operations.monitor``):
readings, the thermal ladder, degraded modes (including ones drilled on purpose at the desk),
the 75% prune request and the external heartbeat. Its result is the status file's
``operations`` section, which the scheduler and Brain read.
"""

import json
import os
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from aiplatform.audit_logger.chain import Json
from aiplatform.audit_logger.client import AuditSink
from aiplatform.audit_logger.log import utc_now
from aiplatform.operations.modes import BY_ID
from aiplatform.operations.monitor import Monitor
from aiplatform.operations.sensors import Readings
from aiplatform.watchdog.breaker import CrashLoopBreaker
from aiplatform.watchdog.control import ServiceControl, ServiceState
from aiplatform.watchdog.records import RecordInbox

HEALTH_FAILURES_BEFORE_RESTART = 3


@dataclass(frozen=True)
class WatchedService:
    """One service the watchdog looks after."""

    name: str
    label: str
    health_url: str | None = None


def load_services(path: Path) -> list[WatchedService]:
    """Read ``{"services": [{"name", "label", "health_url"?}, ...]}``."""
    data = json.loads(path.read_text())
    return [WatchedService(**entry) for entry in data["services"]]


def http_health(url: str) -> bool:
    """True when ``GET url`` answers 200 within 5 seconds (loopback only, spec 7.3)."""
    if not url.startswith("http://127.0.0.1:"):
        return False
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return bool(response.status == 200)
    except OSError:
        return False


@dataclass
class _Seen:
    runs: int | None = None
    health_failures: int = 0


@dataclass
class WatchdogParts:
    """What the watchdog acts through; tests swap these for fakes."""

    control: ServiceControl
    audit: AuditSink
    status_path: Path
    breaker: CrashLoopBreaker = field(default_factory=CrashLoopBreaker)
    clock: Callable[[], float] = time.monotonic
    probe: Callable[[str], bool] = http_health
    inbox: RecordInbox | None = None
    wall_clock: Callable[[], float] = time.time
    monitor: Monitor | None = None
    readings: Callable[[], Readings] = Readings
    drills_path: Path | None = None


class Watchdog:
    """Watches services and trips the crash-loop breaker."""

    def __init__(self, services: list[WatchedService], parts: WatchdogParts) -> None:
        """Watch ``services``; services stopped by an earlier run stay stopped."""
        self.services = services
        self.parts = parts
        self.tripped: set[str] = set(self._previous_status().get("tripped", []))
        self._seen = {s.name: _Seen() for s in services}
        self._states: dict[str, ServiceState | None] = {}
        self._operations: Json = {}
        if parts.monitor is not None:
            parts.monitor.degraded.restore(
                self._previous_status().get("operations", {}).get("degraded")
            )

    def _previous_status(self) -> Json:
        try:
            status = json.loads(self.parts.status_path.read_text())
        except (OSError, ValueError):
            return {}
        return status if isinstance(status, dict) else {}

    def tick(self) -> None:
        """Act on signed control records, check every service once, and write the status file."""
        self._apply_records()
        for service in self.services:
            if service.name not in self.tripped:
                self._check(service)
        self._operations_tick()
        self._write_status()

    def _operations_tick(self) -> None:
        monitor = self.parts.monitor
        if monitor is None:
            return
        for mode_id, on in _drills(self.parts.drills_path).items():
            entry = monitor.degraded.active.get(mode_id)
            if on and entry is None:
                monitor.degraded.set(mode_id, True, detail="drill at the desk", drill=True)
            elif not on and entry is not None and entry.drill:
                monitor.degraded.set(mode_id, False, detail="drill at the desk", drill=True)
        self._operations = monitor.tick(self.parts.readings())

    def _apply_records(self) -> None:
        if self.parts.inbox is None:
            return
        accepted, rejected = self.parts.inbox.take(self.parts.wall_clock())
        for refused in rejected:
            self.parts.audit.emit(
                {
                    "event": "control_record",
                    "component": "watchdog",
                    "target": refused.name,
                    "result": "rejected",
                    "detail": {"reason": refused.reason},
                }
            )
        by_name = {s.name: s for s in self.services}
        for record in accepted:
            service = by_name.get(record.target)
            if service is None:
                self.parts.audit.emit(
                    {
                        "event": "control_record",
                        "component": "watchdog",
                        "target": record.target,
                        "result": "unknown_service",
                    }
                )
                continue
            self.tripped.discard(service.name)
            self._seen[service.name] = _Seen()
            self.parts.control.restart(service.label)
            self._emit("service_restart", service, f"control_record:{record.id}")

    def _check(self, service: WatchedService) -> None:
        state = self.parts.control.state(service.label)
        self._states[service.name] = state
        if state is None:
            return
        seen = self._seen[service.name]
        restarts = 0 if seen.runs is None else max(0, state.runs - seen.runs)
        seen.runs = state.runs
        for _ in range(restarts):
            if self._count_restart(service):
                return
        if state.running and service.health_url:
            self._check_health(service, seen)

    def _check_health(self, service: WatchedService, seen: _Seen) -> None:
        if self.parts.probe(service.health_url or ""):
            seen.health_failures = 0
            return
        seen.health_failures += 1
        if seen.health_failures >= HEALTH_FAILURES_BEFORE_RESTART:
            seen.health_failures = 0
            self.parts.control.restart(service.label)
            self._emit("service_restart", service, "health_failed")

    def _count_restart(self, service: WatchedService) -> bool:
        if not self.parts.breaker.record_restart(service.name, self.parts.clock()):
            return False
        self.parts.control.stop(service.label)
        self.tripped.add(service.name)
        self._emit("alert", service, "crash_loop_stopped")
        return True

    def _emit(self, event: str, service: WatchedService, result: str) -> None:
        self.parts.audit.emit(
            {
                "event": event,
                "component": "watchdog",
                "target": service.name,
                "result": result,
                "detail": {"restarts_in_window": self.parts.breaker.recent(service.name)},
            }
        )

    def _service_status(self, service: WatchedService) -> Json:
        state = self._states.get(service.name)
        if service.name in self.tripped:
            label = "stopped_crash_loop"
        elif state is None:
            label = "not_loaded"
        else:
            label = "running" if state.running else "not_running"
        return {
            "state": label,
            "pid": state.pid if state else None,
            "restarts_in_window": self.parts.breaker.recent(service.name),
        }

    def _write_status(self) -> None:
        status: Json = {
            "time": utc_now(),
            "tripped": sorted(self.tripped),
            "services": {s.name: self._service_status(s) for s in self.services},
        }
        if self._operations:
            status["operations"] = self._operations
        path = self.parts.status_path
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(status, indent=2) + "\n")
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)


def _drills(path: Path | None) -> dict[str, bool]:
    """Modes drilled at the desk, from a root-owned file; anything else is ignored."""
    if path is None:
        return {}
    try:
        if path.stat().st_uid != os.geteuid():
            return {}
        drills = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(drills, dict):
        return {}
    return {str(k): bool(v) for k, v in drills.items() if k in BY_ID}
