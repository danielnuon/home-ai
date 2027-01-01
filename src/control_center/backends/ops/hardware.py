"""Project only allowed numeric fields from a single operations sample into Brain.

The watchdog may be older than Brain. No measurement is inferred from missing data, and a
malformed value cannot suppress a different sensor or substitute a raw device identifier.
"""

import re
from datetime import datetime
from typing import Any, Literal

from control_center.contract.status import MiniHardware, PressureLevel

_MAX_BYTES = (1 << 53) - 1
# The decoder normalizes offset minutes such as +01:90. Reject them before testing freshness.
_SAMPLE_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:[.][0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _stamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not _SAMPLE_TIME.fullmatch(value):
        return None
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    return stamp if stamp.utcoffset() is not None else None


def _integer(value: object, low: int = 0, high: int = _MAX_BYTES) -> int | None:
    return value if type(value) is int and low <= value <= high else None


def _percentage(value: object) -> float | None:
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    return float(value) if 0 <= value <= 100 else None


def _pressure(memory: object) -> PressureLevel | None:
    level = memory.get("level") if isinstance(memory, dict) else None
    if level == "critical":
        return "critical"
    if level == "warning":
        return "warning"
    return "normal" if level == "normal" else None


def _thermal(thermal: object) -> Literal["nominal", "fair", "serious", "critical"] | None:
    state = thermal.get("state") if isinstance(thermal, dict) else None
    if state == "critical":
        return "critical"
    if state == "serious":
        return "serious"
    if state == "fair":
        return "fair"
    return "nominal" if state == "nominal" else None


def measured_hardware(ops: dict[str, Any]) -> MiniHardware | None:
    """Select the watchdog's last actual sample, with no synthetic fallback.

    Args:
        ops: The existing operations.status response.

    Returns:
        Measured fields with their original timestamp, or None before the first reading.
    """
    raw = ops.get("hardware")
    if not isinstance(raw, dict):
        return None
    when = _stamp(raw.get("sampled_at"))
    if when is None:
        return None
    total = _integer(raw.get("memory_total_bytes"), 1)
    capacity = _integer(raw.get("disk_total_bytes"), 1)
    return MiniHardware(
        sampled_at=when,
        cpu_percent=_percentage(raw.get("cpu_percent")),
        core_count=_integer(raw.get("core_count"), 1, 4096),
        gpu_percent=_percentage(raw.get("gpu_percent")),
        memory_total_bytes=total,
        memory_used_bytes=_integer(raw.get("memory_used_bytes"), high=total or _MAX_BYTES),
        swap_used_bytes=_integer(raw.get("swap_used_bytes")),
        disk_total_bytes=capacity,
        disk_free_bytes=_integer(raw.get("disk_free_bytes"), high=capacity or _MAX_BYTES),
        pressure=_pressure(ops.get("memory")),
        thermal=_thermal(ops.get("thermal")),
        simulated=False,
    )
