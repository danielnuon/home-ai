"""Video qualification probe for Phase M0 hardware acceptance.

Checks an offline video timing sample against the measured acceptance bar.
"""

# ruff: noqa: PLR0913,PLR0917
from collections.abc import Sequence
from math import isfinite


def qualifies(
    seconds: int,
    height: int,
    wall_s: float,
    pressure: Sequence[str],
    final_mode: str,
    completed: bool,
) -> bool:
    """Return True when a video render meets the Phase M0 acceptance bar.

    A successful render within the 3-hour default window requires:
    - exact int duration (seconds)
    - height of 720 or 480
    - completed is True
    - positive finite elapsed wall_s up to 10800 inclusive (reject bool)
    - at least one pressure sample, each exactly 'normal' or 'warning'
    - final mode exactly 'L'

    Args:
        seconds: Render duration in seconds; must be an int.
        height: Render height; must be 720 or 480.
        wall_s: Elapsed wall-clock time in seconds; must be positive, finite,
            not a bool, and <= 10800.
        pressure: Sequence of pressure readings; each must be 'normal' or
            'warning', and the sequence must be non-empty.
        final_mode: Final pool mode; must be exactly 'L'.
        completed: Whether the render completed successfully; must be True.

    Returns:
        True if the render qualifies, False otherwise.
    """
    if not isinstance(seconds, int) or isinstance(seconds, bool):
        return False
    if height not in (720, 480):
        return False
    if completed is not True:
        return False
    if isinstance(wall_s, bool) or not isfinite(wall_s) or wall_s <= 0 or wall_s > 10800:
        return False
    if not pressure or not all(p in ("normal", "warning") for p in pressure):
        return False
    return final_mode == "L"
