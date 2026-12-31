"""Video qualification probe for Phase M0 hardware acceptance.

Checks an offline video timing sample against the measured acceptance bar.
"""

# ruff: noqa: PLR0913,PLR0917
from collections.abc import Iterable, Sequence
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
    - an int duration: exactly 5 seconds at 720, 3 to 5 seconds at 480
    - height of 720 or 480
    - completed is True
    - positive finite elapsed wall_s up to 10800 inclusive (reject bool)
    - at least one pressure sample, each exactly 'normal' or 'warning'
    - final mode exactly 'L'

    Args:
        seconds: Clip length in seconds; an int, 5 at height 720 or 3 to 5 at height 480.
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
    shortest = {720: 5, 480: 3}.get(height)
    if shortest is None or not shortest <= seconds <= 5:
        return False
    if completed is not True:
        return False
    if isinstance(wall_s, bool) or not isfinite(wall_s) or wall_s <= 0 or wall_s > 10800:
        return False
    if not pressure or not all(p in ("normal", "warning") for p in pressure):
        return False
    return final_mode == "L"


def choose(
    samples: Iterable[tuple[str, int, int, float, Sequence[str], str, bool]],
) -> tuple[str, int, int] | None:
    """Choose the primary video tier before considering any fallback.

    Iterates over samples, filters qualifying entries with non-blank model
    names, then selects the best candidate: 720p preferred over 480p,
    then lowest elapsed wall_s, then lexicographically smallest model id.

    Args:
        samples: Iterable of (model, seconds, height, wall_s, pressure,
            final_mode, completed) tuples.

    Returns:
        The chosen (model, seconds, height) tuple, or None if no qualifying
        candidate exists.
    """
    best: tuple[str, int, int, float] | None = None
    for model, seconds, height, wall_s, pressure, final_mode, completed in samples:
        if not model.strip():
            continue
        if not qualifies(seconds, height, wall_s, pressure, final_mode, completed):
            continue
        candidate = (model, seconds, height, wall_s)
        if best is None:
            best = candidate
            continue
        b_height = best[2]
        if height > b_height or (
            height == b_height and (wall_s < best[3] or (wall_s == best[3] and model < best[0]))
        ):
            best = candidate
    if best is None:
        return None
    return (best[0], best[1], best[2])
