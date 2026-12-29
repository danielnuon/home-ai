"""Release-scoped public job states for Brain, independent of its recent activity window.

No job can opt in through its own metadata. Only the reviewed plan in the queue checkout
can name jobs, and being named never overrides the queue's existing privacy decisions.
"""

import json
import os
import re
import stat
from pathlib import Path
from typing import Any

_PLAN = Path(__file__).resolve().parents[2] / "src/control_center/data/build_progress.json"
_MAX_PLAN = 256 * 1024
_MAX_TARGETS = 512
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_STATES = frozenset({"pending", "running", "blocked", "review", "done"})


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous repeated fields before a JSON decoder silently picks the last one."""
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("repeated JSON field")
    return values


def _task_ids(roadmap: Any) -> frozenset[str]:
    """Accept only a supported plan with an unambiguous task-to-milestone mapping."""
    if not isinstance(roadmap, dict):
        return frozenset()
    version = roadmap.get("version")
    rows = roadmap.get("milestones")
    if type(version) is not int or version != 1 or not isinstance(rows, list):
        return frozenset()
    found: set[str] = set()
    for row in rows:
        tasks = row.get("tasks", []) if isinstance(row, dict) else None
        if not isinstance(tasks, list):
            return frozenset()
        for key in tasks:
            if not isinstance(key, str) or not _ID.fullmatch(key) or key in found:
                return frozenset()
            found.add(key)
            if len(found) > _MAX_TARGETS:
                return frozenset()
    return frozenset(found)


def release_targets(path: Path = _PLAN) -> frozenset[str]:
    """Read only the bounded, regular release file, without following a final symlink.

    Args:
        path: The build plan in the supervisor's own checkout.

    Returns:
        Exact ids approved for live tracking, or no ids if the plan is absent or invalid.
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= _MAX_PLAN:
                return frozenset()
            raw = os.read(fd, _MAX_PLAN + 1)
            if len(raw) != info.st_size:
                return frozenset()
        finally:
            os.close(fd)
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (OSError, ValueError, RecursionError):
        return frozenset()
    return _task_ids(data.get("roadmap")) if isinstance(data, dict) else frozenset()


def _public_state(task: dict[str, Any]) -> str | None:
    """The task itself must also be explicitly public and eligible for ordinary display."""
    if task.get("job") != "code" or task.get("data_class") != "public":
        return None
    if task.get("was_private", False) is not False or task.get("work_step", False) is not False:
        return None
    state = task.get("state")
    return state if isinstance(state, str) and state in _STATES else None


def visible_states(
    tasks: list[dict[str, Any]], targets: frozenset[str], hidden: set[str]
) -> dict[str, str]:
    """Select only unique, named, public states from the full queue before truncation.

    Args:
        tasks: Complete queue snapshot used to compute the aggregate counts.
        targets: Stable task ids from the release.
        hidden: All private, indirectly private and suppressed task ids.

    Returns:
        Only eligible ids and their current state. No task content leaves this boundary.
    """
    wanted = targets - hidden
    seen: set[str] = set()
    result: dict[str, str] = {}
    for task in tasks:
        key = task.get("id")
        if not isinstance(key, str) or key not in wanted or not _ID.fullmatch(key):
            continue
        if key in seen:
            result.pop(key, None)
            continue
        seen.add(key)
        state = _public_state(task)
        if state is not None:
            result[key] = state
    return result
