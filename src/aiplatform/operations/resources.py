"""Host resource controls (spec 8.11).

The thermal ladder, disk thresholds, Desk mode and the model-time floor for development.

Pure logic over readings, so every rule is tested without the Mac; ``sensors.py`` takes the
readings there. The watchdog turns the results into degraded modes (``modes.py``), which the
scheduler reads to pause job classes.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

THERMAL_ORDER = ("nominal", "fair", "serious", "critical")
STEP_HOLD = timedelta(minutes=2)
"""A thermal state must hold this long before its step is taken (8.11.4) [DEFAULT]."""
CALM_HOLD = timedelta(minutes=10)
"""Minutes at nominal or fair before a step is undone, one step at a time [DEFAULT]."""

DISK_THRESHOLDS = (75, 85, 90, 95)
"""Used-space percentages with an action (8.11.5) [DEFAULT]."""
DEVELOPMENT_FLOOR_GB = 200
"""Working-drive space kept free for development (8.11.5) [DEFAULT]."""

DESK_PROPOSE_GB = 8.0
DESK_PROPOSE_AFTER = timedelta(minutes=5)
DESK_IDLE_END = timedelta(hours=4)
"""Desk mode is proposed above 8GB for 5 minutes and ends after 4 idle hours (8.11.2)."""

MODEL_TIME_FLOOR_PCT = 50
"""Pipelines B and C's share of pool generation time while their work is queued (8.11.7)."""
ENGINEERING_ROLES = ("ENG-", "QA-", "REV-", "SEC-", "ARC-", "MNT-", "REL-", "GOV-")
"""Role prefixes of Pipelines B and C (14.1); their calls count toward the floor."""
OWNER_FACING_ROLES = ("lead:", "GATE-")
"""Owner chat and gate reviews: never counted on either side of the floor (8.11.7)."""


@dataclass
class ThermalLadder:
    """The applied thermal step: ``nominal`` (no action), ``serious`` or ``critical``."""

    step: str = "nominal"
    _since: dict[str, datetime] = field(default_factory=dict)
    """Since when the readings are at ``serious`` or above, and at ``critical``."""
    _calm_since: datetime | None = None
    serious_minutes: dict[str, float] = field(default_factory=dict)
    """Minutes at serious or above per local day, for the System page and Gauge (8.11.4)."""

    def observe(self, state: str, now: datetime, interval_s: float = 30.0) -> str:
        """Feed one reading (every 30 seconds); returns the step now applied."""
        if state not in THERMAL_ORDER:
            return self.step
        for level in ("serious", "critical"):
            if _rank(state) < _rank(level):
                self._since.pop(level, None)
            elif now - self._since.setdefault(level, now) >= STEP_HOLD and _rank(level) > _rank(
                self.step
            ):
                self.step, self._calm_since = level, None
        if THERMAL_ORDER.index(state) >= 2:
            day = now.date().isoformat()
            self.serious_minutes[day] = self.serious_minutes.get(day, 0.0) + interval_s / 60
        if state in ("nominal", "fair") and self.step != "nominal":
            self._calm_since = self._calm_since or now
            if now - self._calm_since >= CALM_HOLD:
                self.step = "serious" if self.step == "critical" else "nominal"
                self._calm_since = now
        elif state not in ("nominal", "fair"):
            self._calm_since = None
        return self.step


def _rank(state: str) -> int:
    """0 for no action (nominal, fair), 1 serious, 2 critical."""
    return max(0, THERMAL_ORDER.index(state) - 1)


def disk_modes(used_pct: Iterable[float]) -> dict[str, bool]:
    """Degraded modes from the drives' used space: 85, 90 and 95 percent (8.11.5)."""
    worst = max(used_pct, default=0.0)
    return {
        "disk_filling": worst >= DISK_THRESHOLDS[1],
        "disk_hold": worst >= DISK_THRESHOLDS[2],
        "disk_critical": worst >= DISK_THRESHOLDS[3],
    }


def needs_prune(used_pct: Iterable[float]) -> bool:
    """Whether any drive has passed 75%, which runs the pruning job at once (12.6)."""
    return any(p >= DISK_THRESHOLDS[0] for p in used_pct)


def next_disk_action(used_pct: float) -> str:
    """What happens at the next threshold, for the System page."""
    actions = {
        75: "prunes at 75%",
        85: "alerts and pauses downloads at 85%",
        90: "holds new work at 90%",
        95: "runs only chat and backups at 95%",
    }
    for threshold in DISK_THRESHOLDS:
        if used_pct < threshold:
            return actions[threshold]
    return "at its last threshold"


def bulk_write_allowed(free_gb: float, size_gb: float, floor_gb: float) -> bool:
    """Whether a model download, image job or Ark build of ``size_gb`` keeps the floor (8.11.5)."""
    return free_gb - size_gb >= floor_gb


def thermal_modes(step: str) -> dict[str, bool]:
    """Degraded modes from the applied thermal step."""
    return {"thermal_serious": step == "serious", "thermal_critical": step == "critical"}


def memory_modes(level: str) -> dict[str, bool]:
    """Degraded modes from macOS memory pressure: normal, warning or critical (8.11.2)."""
    return {"memory_warning": level == "warning", "memory_critical": level == "critical"}


@dataclass
class DeskMode:
    """When Brain proposes Desk mode and when it ends by itself (8.11.2)."""

    on: bool = False
    _over_since: datetime | None = None

    def propose(self, owner_zone_gb: float, now: datetime) -> bool:
        """Whether to propose Desk mode: the Owner zone has stayed above 8GB for 5 minutes."""
        if self.on or owner_zone_gb <= DESK_PROPOSE_GB:
            self._over_since = None
            return False
        self._over_since = self._over_since or now
        return now - self._over_since >= DESK_PROPOSE_AFTER

    def should_end(self, idle: timedelta) -> bool:
        """Whether Desk mode ends: on, and nobody has used the desk for 4 hours."""
        return self.on and idle >= DESK_IDLE_END


@dataclass(frozen=True)
class ModelTime:
    """Development's share of pool generation time over the last 24 hours (8.11.7)."""

    share_pct: int
    floor_pct: int
    engineering_s: float
    other_s: float

    @property
    def at_risk(self) -> bool:
        """Below the floor, with engineering work in the window."""
        return self.engineering_s > 0 and self.share_pct < self.floor_pct


def model_time(calls: Iterable[Mapping[str, object]], now: datetime) -> ModelTime:
    """Engineering's share of generation time, from the ledger's ``calls`` rows.

    A call's time is its prefill plus decode milliseconds. Owner chat and gate reviews are left
    out on both sides, since they preempt everything anyway.
    """
    start = now - timedelta(hours=24)
    engineering = other = 0.0
    for call in calls:
        when = datetime.fromisoformat(str(call["time"]))
        if when < start:
            continue
        role = str(call["role"])
        if role.startswith(OWNER_FACING_ROLES):
            continue
        seconds = (float(str(call["prefill_ms"])) + float(str(call["decode_ms"]))) / 1000
        if role.startswith(ENGINEERING_ROLES):
            engineering += seconds
        else:
            other += seconds
    total = engineering + other
    share = round(100 * engineering / total) if total else 100
    return ModelTime(share, MODEL_TIME_FLOOR_PCT, engineering, other)
