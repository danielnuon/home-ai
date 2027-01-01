"""Read only aggregate Mac counters from bounded system utility output.

No identifiers, paths, command output or per-process records belong in the watcher's status.
A malformed or unsupported reading is unavailable. Real zeros are retained.
"""

import plistlib
import re
from xml.parsers.expat import ExpatError

from aiplatform.operations.mini_usage import used_bytes

REGISTRY_LIMIT = 2 * 1024 * 1024
TEXT_LIMIT = 16 * 1024
SAFE_INTEGER = (1 << 53) - 1
_VM_HEADER = re.compile(r"Mach Virtual Memory Statistics: \(page size of (4096|16384) bytes\)")
_VM_KEYS = ("Pages active", "Pages wired down", "Pages occupied by compressor")
_SWAP = re.compile(r"\bused[ \t]*=[ \t]*([0-9]{1,12}(?:\.[0-9]{1,6})?)([MG])(?=[ \t\r\n]|$)")


def _counts(lines: list[str]) -> dict[str, int]:
    """Take exactly one count for each relevant page category."""
    counts: dict[str, int] = {}
    for line in lines:
        if line.startswith("Mach Virtual Memory Statistics"):
            return {}
        label, _, value = line.partition(":")
        label = label.strip()
        if label not in _VM_KEYS:
            continue
        match = re.fullmatch(r"([0-9]{1,16})\.", value.strip())
        if label in counts or match is None:
            return {}
        counts[label] = int(match[1])
    return counts


def vm_bytes(text: str, total_bytes: int) -> int | None:
    """Estimate active, wired and physically compressed memory with the reported page size.

    Args:
        text: ASCII output of one vm_stat invocation.
        total_bytes: Physical memory on this Mac.

    Returns:
        Estimated bytes, or None for a missing, incomplete or inconsistent sample.
    """
    if len(text) > TEXT_LIMIT or not text.isascii():
        return None
    lines = text.splitlines()
    header = _VM_HEADER.fullmatch(lines[0]) if lines else None
    if header is None:
        return None
    pages = _counts(lines[1:])
    if len(pages) != len(_VM_KEYS):
        return None
    return used_bytes(
        int(header[1]), pages[_VM_KEYS[0]], pages[_VM_KEYS[1]], pages[_VM_KEYS[2]], total_bytes
    )


def swap_bytes(text: str) -> int | None:
    """Read the single used field of a swap report, retaining small positive values.

    Args:
        text: Output of sysctl -n vm.swapusage.

    Returns:
        Bytes rounded to the nearest integer, or None if unavailable.
    """
    if len(text) > TEXT_LIMIT or not text.isascii() or len(re.findall(r"\bused\b", text)) != 1:
        return None
    match = _SWAP.search(text)
    if match is None:
        return None
    count = round(float(match[1]) * (2**20 if match[2] == "M" else 2**30))
    return count if count <= SAFE_INTEGER else None


class _DeviceFields(dict[str, object]):
    """Reject ambiguous readings before plistlib can silently overwrite an earlier key."""

    def __setitem__(self, key: str, value: object) -> None:
        if key in self:
            raise ValueError("duplicate device field")
        super().__setitem__(key, value)


def gpu_percent(data: bytes) -> float | None:
    """Extract device utilization from a single Apple GPU, ignoring every other field.

    Args:
        data: The property list emitted by ioreg for AGXAccelerator.

    Returns:
        Overall percentage, or None if a single measured reading is unavailable.
    """
    if not data or len(data) > REGISTRY_LIMIT:
        return None
    try:
        devices = plistlib.loads(data, fmt=plistlib.FMT_XML, dict_type=_DeviceFields)
    # plistlib raises AttributeError for malformed XML dates, including unrelated fields.
    except (
        ExpatError,
        AttributeError,
        ValueError,
        TypeError,
        OverflowError,
        RecursionError,
        LookupError,
    ):
        return None
    if not isinstance(devices, list) or len(devices) != 1 or not isinstance(devices[0], dict):
        return None
    stats = devices[0].get("PerformanceStatistics")
    value = stats.get("Device Utilization %") if isinstance(stats, dict) else None
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    return float(value) if 0 <= value <= 100 else None
