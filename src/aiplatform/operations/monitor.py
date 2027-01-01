"""The watchdog's operations tick (spec 12.3, 12.4, 12.7, 8.11).

Each tick the watchdog takes readings, steps the thermal ladder, sets or clears the degraded
modes they imply, asks for a prune when a drive passes 75%, and pings the heartbeat every 5
minutes (the ``/fail`` signal when the gate is down). The result is the ``operations`` section of
the watchdog's status file, which the scheduler and Brain read; neither can write it.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from aiplatform.audit_logger.chain import Json
from aiplatform.audit_logger.client import AuditSink
from aiplatform.operations import resources
from aiplatform.operations.heartbeat import Heartbeat
from aiplatform.operations.mini_usage import snapshot
from aiplatform.operations.modes import DegradedModes
from aiplatform.operations.sensors import Readings

OFF_GRID_AFTER = timedelta(minutes=15)
"""The internet must be unreachable this long before off-grid mode (12.3) [DEFAULT]."""


@dataclass
class MonitorConfig:
    """What the monitor expects of this Mac."""

    expect_drive: bool = False
    """A working drive is in use, so its absence is a degraded mode (decision 210: none yet)."""
    heartbeat_enabled: Callable[[], bool] = lambda: True
    interval_s: float = 20.0


@dataclass
class Monitor:
    """Readings in, degraded modes, heartbeat and the status section out."""

    audit: AuditSink
    heartbeat: Heartbeat
    config: MonitorConfig = field(default_factory=MonitorConfig)
    ladder: resources.ThermalLadder = field(default_factory=resources.ThermalLadder)
    modes: DegradedModes | None = None
    _offline_since: datetime | None = None
    _last: Readings | None = None
    _hardware: dict[str, object] | None = None
    prune_wanted: bool = False

    def __post_init__(self) -> None:
        """Keep the degraded modes with the same audit sink."""
        if self.modes is None:
            self.modes = DegradedModes(self.audit)

    @property
    def degraded(self) -> DegradedModes:
        """The degraded modes; always set after construction."""
        assert self.modes is not None
        return self.modes

    def tick(self, readings: Readings, now: datetime | None = None) -> Json:
        """Act on one set of readings and return the status section."""
        now = now or datetime.now(UTC)
        try:
            self._hardware = (
                snapshot(self._last.hardware if self._last else None, readings.hardware, now)
                if readings.hardware is not None
                else None
            )
        except (TypeError, ValueError, OverflowError):
            self._hardware = None  # counter resets cannot stop the safety checks
        self._last = readings
        step = self.ladder.observe(readings.thermal, now, interval_s=self.config.interval_s)
        self.degraded.sync(self._detect(readings, step, now))
        used = [d.used_pct for d in readings.drives]
        self.prune_wanted = resources.needs_prune(used)
        if self.config.heartbeat_enabled() and self.heartbeat.due(now):
            self.heartbeat.ping(now, healthy=readings.gate_up is not False)
        return self.status(now)

    def _detect(self, readings: Readings, step: str, now: datetime) -> dict[str, bool]:
        detected: dict[str, bool] = {}
        detected |= resources.thermal_modes(step)
        if readings.memory in ("normal", "warning", "critical"):
            detected |= resources.memory_modes(readings.memory)
        detected |= resources.disk_modes(d.used_pct for d in readings.drives)
        if readings.owner_session is not None:
            detected["no_owner_session"] = not readings.owner_session
        if self.config.expect_drive and readings.drive_mounted is not None:
            detected["drive_missing"] = not readings.drive_mounted
        if readings.colima_up is not None:
            detected["colima_down"] = not readings.colima_up
        if readings.gate_up is not None:
            detected["gate_down"] = not readings.gate_up
        if readings.internet_up is not None:
            if readings.internet_up:
                self._offline_since = None
            else:
                self._offline_since = self._offline_since or now
            detected["off_grid"] = bool(
                self._offline_since and now - self._offline_since >= OFF_GRID_AFTER
            )
        return detected

    def status(self, now: datetime | None = None) -> Json:
        """The ``operations`` section of the watchdog's status file."""
        now = now or datetime.now(UTC)
        readings = self._last or Readings()
        today = now.date().isoformat()
        return {
            "time": now.isoformat(timespec="seconds"),
            "degraded": self.degraded.to_json(),
            "paused_classes": self.degraded.paused_classes(),
            "prune_wanted": self.prune_wanted,
            "memory": {"level": readings.memory, "swap_gb": readings.swap_gb},
            "thermal": {
                "state": readings.thermal,
                "step": self.ladder.step,
                "serious_minutes_today": round(self.ladder.serious_minutes.get(today, 0.0)),
            },
            "drives": [
                {
                    "id": d.id,
                    "name": d.name,
                    "used_pct": d.used_pct,
                    "free_gb": d.free_gb,
                    "size_gb": d.size_gb,
                }
                for d in readings.drives
            ],
            "owner_session": readings.owner_session,
            "heartbeat": self.heartbeat.to_json(),
            "hardware": self._hardware.copy() if self._hardware is not None else None,
        }
