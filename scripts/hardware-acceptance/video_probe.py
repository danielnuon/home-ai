"""Video qualification probe for Phase M0 hardware acceptance.

Checks an offline video timing sample against the measured acceptance bar.
"""

# ruff: noqa: PLR0913,PLR0917
from collections.abc import Callable, Iterable, Sequence
from math import isfinite
from threading import Thread

SAMPLE_EVERY_S = 5.0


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
        seconds: Clip length in seconds; an int, 5 at height 720 or
            3 to 5 at height 480.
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


def measure(
    model: str,
    seconds: int,
    height: int,
    render: Callable[[], bool],
    pressure: Callable[[], str],
    mode: Callable[[], str],
    clock: Callable[[], float],
    every_s: float = SAMPLE_EVERY_S,
) -> tuple[str, int, int, float, list[str], str, bool]:
    """Measure one offline test clip.

    Takes one pressure reading before the start, one every `every_s` in a
    thread while `render` runs, and one after it.  `completed` is True only
    when `render` returned True.  An exception from `render` gives False, but
    KeyboardInterrupt propagates.  A `pressure` reading that raises is kept
    as "unknown", which `qualifies` refuses.  The final mode is read after
    `render` ended.  The thread has always ended when `measure` returns.

    Args:
        model: Model identifier string.
        seconds: Clip length in seconds.
        height: Render height.
        render: Callable that returns True on success; may raise.
        pressure: Callable that returns a pressure reading string.
        mode: Callable that returns the current pool mode string.
        clock: Callable that returns the current wall-clock time.
        every_s: Sampling interval in seconds.

    Returns:
        A tuple of (model, seconds, height, wall_s, pressure_readings,
        final_mode, completed).

    Raises:
        KeyboardInterrupt: When the render callable raises KeyboardInterrupt.
    """
    readings: list[str] = []

    # Pressure reading before start
    try:
        readings.append(pressure())
    except Exception:  # noqa: BLE001
        readings.append("unknown")

    start_time = clock()
    completed = False
    got_ki = False

    def _run() -> None:
        nonlocal completed, got_ki
        try:
            completed = render()
        except KeyboardInterrupt:
            got_ki = True
        except Exception:  # noqa: BLE001
            completed = False

    t = Thread(target=_run)
    t.start()

    while t.is_alive():
        elapsed = clock() - start_time
        if elapsed >= every_s:
            try:
                readings.append(pressure())
            except Exception:  # noqa: BLE001
                readings.append("unknown")
        t.join(timeout=0.001)

    # Wait for thread to finish (belt and suspenders)
    t.join()

    # Pressure reading after render
    try:
        readings.append(pressure())
    except Exception:  # noqa: BLE001
        readings.append("unknown")

    wall_s = clock() - start_time
    final_mode = mode()

    if got_ki:
        raise KeyboardInterrupt

    return model, seconds, height, wall_s, readings, final_mode, completed


def _worst_pressure(pressure: Sequence[str]) -> str:
    """Return the worst pressure reading from a sequence.

    Ranks normal, then warning, then any other reading
    (keeps the first non-normal reading).

    Args:
        pressure: Sequence of pressure reading strings.

    Returns:
        The worst pressure reading string.
    """
    for p in pressure:
        if p != "normal":
            return p
    return "normal"


def report(
    samples: Sequence[tuple[str, int, int, float, Sequence[str], str, bool]],
) -> str:
    """Produce a sorted JSON report string with a final newline.

    Each sample is annotated with `qualifies` and `worst_pressure`.
    `worst_pressure` ranks normal, then warning, then any other reading
    (keep the first such reading).

    Args:
        samples: Sequence of (model, seconds, height, wall_s, pressure,
            final_mode, completed) tuples.

    Returns:
        A JSON string with version, samples list, and chosen entry.
    """
    import json

    sample_list: list[dict[str, object]] = []
    qualifying: list[tuple[str, int, int, float, Sequence[str], str, bool]] = []

    for sample in samples:
        model, seconds, height, wall_s, pressure, final_mode, completed = sample
        qual = qualifies(seconds, height, wall_s, pressure, final_mode, completed)
        if qual:
            qualifying.append(sample)

        sample_obj: dict[str, object] = {
            "model": model,
            "seconds": seconds,
            "height": height,
            "wall_s": wall_s,
            "worst_pressure": _worst_pressure(pressure),
            "final_mode": final_mode,
            "completed": completed,
            "qualifies": qual,
        }
        sample_list.append(sample_obj)

    chosen = choose(qualifying) if qualifying else None
    if chosen is not None:
        chosen_obj: dict[str, object] | None = {
            "model": chosen[0],
            "seconds": chosen[1],
            "height": chosen[2],
        }
    else:
        chosen_obj = None

    result = {
        "version": 1,
        "samples": sample_list,
        "chosen": chosen_obj,
    }

    return json.dumps(result, sort_keys=True) + "\n"
