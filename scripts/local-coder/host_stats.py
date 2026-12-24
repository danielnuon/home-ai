"""Host statistics for macOS memory pressure and swap usage.

Provides helpers to parse sysctl output for memory pressure level and
swap usage, and a convenience function to read both from the host.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from typing import Any

_SWAP_USED = re.compile(r"\bused = (\d+(?:\.\d+)?)([MG])(?!\w)", re.ASCII)


def parse_pressure_level(text: str) -> int | None:
    """Parse a memory pressure level from sysctl output.

    The *text* is the output of ``sysctl -n kern.memorystatus_vm_pressure_level``,
    which is a whole number: 1 (normal), 2 (warning), or 4 (critical).

    Args:
        text: The raw string output from the sysctl command.

    Returns:
        1, 2, or 4 when the stripped text matches one of those values;
        otherwise ``None``.
    """
    stripped = text.strip()
    if stripped in ("1", "2", "4"):
        return int(stripped)
    return None


def parse_swap_used_mb(text: str) -> float | None:
    """Parse swap usage in megabytes from sysctl output.

    The *text* is the output of ``sysctl -n vm.swapusage``, for example
    ``total = 2048.00M  used = 1234.50M  free = 813.50M  (encrypted)``.

    Args:
        text: The raw string output from the sysctl command.

    Returns:
        The number after ``used = `` in megabytes as a float.
        A ``G`` suffix means times 1024. Returns ``None`` when the
        ``used = `` field is not found or when the value is in any
        other form.
    """
    match = _SWAP_USED.search(text)
    if match is None:
        return None
    value = float(match.group(1))
    unit = match.group(2)
    if unit == "G":
        return value * 1024.0
    return value


def read_host(run: Callable[..., Any] = subprocess.run) -> dict[str, int | float | None]:
    """Read host memory pressure and swap usage.

    Runs two macOS sysctl commands to gather memory pressure level and
    swap usage.  A non-zero return code, ``OSError``, ``ValueError``, or
    ``subprocess.TimeoutExpired`` makes that one value ``None``.
    This function never raises.

    Args:
        run: The subprocess run callable to use (default: ``subprocess.run``).

    Returns:
        A dict with keys ``"pressure_level"`` and ``"swap_used_mb"``,
        each being an ``int``, ``float``, or ``None``.
    """
    result: dict[str, int | float | None] = {
        "pressure_level": None,
        "swap_used_mb": None,
    }
    try:
        proc = run(
            ["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        if proc.returncode == 0:
            result["pressure_level"] = parse_pressure_level(proc.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass

    try:
        proc = run(
            ["sysctl", "-n", "vm.swapusage"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        if proc.returncode == 0:
            result["swap_used_mb"] = parse_swap_used_mb(proc.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass

    return result
