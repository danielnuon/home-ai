"""How busy the queue is, for the parallel burst lane's build gate (decision 256, spec v2 4.4.1).

The lane is built only if a week of queue data shows at least 3 runnable eligible jobs for at
least 20% of the queue's active time. The supervisor appends one :func:`sample` line to
``queue/occupancy.jsonl`` at most once a minute while it runs; :func:`gate_report` reads a week of
lines back. A job is *eligible* for the lane when it is a ``code`` job, ``public``, and its spec
says ``burst: allowed``. Pure functions: no files, no clock. Queue tasks oc1-oc2 write the bodies;
Claude wires the supervisor after review.
"""

from collections.abc import Iterable, Mapping
from typing import Any, NoReturn

MIN_ELIGIBLE = 3
"""Runnable eligible jobs that count a minute toward the gate."""
GATE_SHARE = 0.20
"""Share of active minutes that must reach :data:`MIN_ELIGIBLE` for the gate to pass."""
SAMPLE_EVERY_S = 60
"""The supervisor samples at most this often."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def eligible(task: Mapping[str, Any]) -> bool:
    """Whether a task could run on the burst lane.

    True only when ``task.get("job", "code") == "code"``, ``task.get("data_class", "public") ==
    "public"`` and ``task.get("burst") == "allowed"`` (exact strings; anything else is False).

    Args:
        task: One task record as the queue keeps it.

    Returns:
        Whether it is eligible.
    """
    return (
        task.get("job", "code") == "code"
        and task.get("data_class", "public") == "public"
        and task.get("burst") == "allowed"
    )


def sample(time: str, running: int, ready: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """One occupancy line.

    ``{"time": time, "running": running, "ready": <number of ready tasks>,
    "eligible": <number of ready tasks for which eligible() is True>}``. ``ready`` is the
    queue's runnable pending tasks (``Queue.eligible()``), read once.

    Args:
        time: An ISO 8601 timestamp, written as given.
        running: Tasks running now.
        ready: Tasks that could start now.

    Returns:
        The line as a dict, ready for ``json.dumps``.
    """
    items = list(ready)
    return {
        "time": time,
        "running": running,
        "ready": len(items),
        "eligible": sum(1 for t in items if eligible(t)),
    }


def gate_report(lines: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The gate over a set of sample lines.

    A line is *active* when ``running + ready > 0`` and *busy* when it is active and
    ``eligible >= MIN_ELIGIBLE``. Lines missing a key or holding a non-int (bool counts as
    non-int) are skipped and counted in ``skipped``. Returns ``{"active": n, "busy": n,
    "share": busy / active rounded to 3 places (0.0 when active is 0), "passes": share >=
    GATE_SHARE and active > 0, "skipped": n}``.

    Args:
        lines: Decoded ``occupancy.jsonl`` lines.

    Returns:
        The report.
    """
    _ = lines
    _not_written("oc2-occupancy-gate")
