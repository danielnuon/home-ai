"""Video probe: measure candidate encoders for the overnight window (spec v2 5.1, decision 260).

The ``video_probe`` module provides ``candidates``, ``run``, and ``qualifies`` to
evaluate video encoding candidates on the local Mac. ``run`` takes an injected
runner so tests can use fakes. Results report ``peak_pressure`` and
``pool_mode_after`` for the 5.1 qualification rule. The overnight window is a
named constant.

This file is a protected path (spec v2 9.3.3).
"""

from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

OVERNIGHT_WINDOW_S = 10800
"""Seconds in the overnight encoding window (3 hours)."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def candidates(root: Path) -> list[str]:
    """Return candidate encoder names found under ``root``.

    Scans the folder at ``root`` for available video encoder candidates.

    Args:
        root: The folder to scan for candidates.

    Returns:
        A list of candidate encoder name strings.
    """
    _ = root
    _not_written("video-probe")


def run(
    candidate: str,
    seconds: int,
    resolution: str,
    timeout_s: int,
    runner: Callable[[list[str], int], tuple[int, str]],
) -> dict:
    """Run one video encoding candidate and measure its performance.

    Executes the candidate encoder with the given parameters, measuring wall time
    and peak memory. Reports ``peak_pressure`` (one of ``"normal"``, ``"warning"``,
    ``"critical"``) and ``pool_mode_after`` (the pool mode string after the run).

    Args:
        candidate: The encoder candidate name.
        seconds: Duration of the test video in seconds.
        resolution: The resolution string (e.g. ``"1920x1080"``).
        timeout_s: Maximum wall time in seconds before the run is killed.
        runner: The injected runner callable that takes ``(argv, timeout)`` and
            returns ``(exit_code, output)``.

    Returns:
        A dict with keys ``success`` (bool), ``wall_time_s`` (float),
        ``peak_memory_mb`` (float), ``peak_pressure`` (``"normal"``, ``"warning"``,
        or ``"critical"``), and ``pool_mode_after`` (str).
    """
    _ = (candidate, seconds, resolution, timeout_s, runner)
    _not_written("video-probe")


def qualifies(result: dict) -> bool:
    """Determine whether a run result meets the 5.1 qualification rule.

    Uses ``peak_pressure`` and ``pool_mode_after`` from the result; never
    infers pool mode from ``success`` and never uses a fixed megabyte number.

    Args:
        result: The dict returned by ``run``.

    Returns:
        True when the result qualifies for the overnight window.
    """
    _ = result
    _not_written("video-probe")
