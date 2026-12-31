"""Detect indirect deadlocks before accepting both halves of a repair split."""

import re
from collections import deque
from collections.abc import Mapping

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _valid_id(id_: str) -> bool:
    """Return True if *id_* matches the task-id pattern."""
    return bool(_ID_RE.fullmatch(id_))


def _is_valid_row(row: object) -> bool:
    """Return True if *row* is a valid task mapping with valid list fields."""
    if not isinstance(row, Mapping):
        return False
    for _key in ("depends_on", "replaced_by", "gates"):
        val = row.get(_key)
        if val is not None and not isinstance(val, list):
            return False
    return True


def _ids_in_row(row: Mapping[str, object], key: str) -> list[str]:
    """Extract valid string ids from a list field in *row*."""
    val = row.get(key, [])
    return [d for d in val if isinstance(d, str)]


def _gather_edges(row: Mapping[str, object]) -> list[str]:
    """Return all dependency edges from *row* (depends_on + replaced_by)."""
    return _ids_in_row(row, "depends_on") + _ids_in_row(row, "replaced_by")


def _gather_done_targets(row: Mapping[str, object]) -> list[str]:
    """Return done: gate targets from *row*."""
    targets: list[str] = []
    for gate in row.get("gates", []):
        if isinstance(gate, str) and gate.startswith("done:"):
            other = gate.removeprefix("done:")
            if _valid_id(other):
                targets.append(other)
    return targets


def _collect_reachable(
    children: tuple[str, str], tasks: Mapping[str, Mapping[str, object]]
) -> set[str] | None:
    """BFS from *children* following depends_on, replaced_by, done: gates.

    Returns None if a reachable row is missing or malformed.
    """
    visited: set[str] = set()
    queue: deque[str] = deque(children)
    while queue:
        tid = queue.popleft()
        if tid in visited:
            continue
        visited.add(tid)
        row = tasks.get(tid)
        if row is None or not isinstance(row, Mapping):
            return None
        for dep in _gather_edges(row):
            if dep not in visited:
                queue.append(dep)
        for target in _gather_done_targets(row):
            if target not in visited:
                queue.append(target)
    return visited


def _build_adj(
    reachable: set[str], tasks: Mapping[str, Mapping[str, object]]
) -> dict[str, set[str]]:
    """Build adjacency for reachable tasks, keeping only reachable neighbours."""
    adj: dict[str, set[str]] = {}
    for tid in reachable:
        row = tasks[tid]
        edges: set[str] = set()
        for dep in _gather_edges(row):
            if dep in reachable:
                edges.add(dep)
        for target in _gather_done_targets(row):
            if target in reachable:
                edges.add(target)
        adj[tid] = edges
    return adj


def _dfs_cycle(adj: dict[str, set[str]], start: str) -> bool:
    """Iterative DFS cycle check starting from *start*."""
    GRAY, BLACK = 1, 2
    color: dict[str, int] = {}
    stack: list[tuple[str, int]] = [(start, 0)]
    while stack:
        node, idx = stack[-1]
        if idx == 0:
            color[node] = GRAY
        neighbors = sorted(adj[node])
        if idx < len(neighbors):
            neighbor = neighbors[idx]
            stack[-1] = (node, idx + 1)
            if neighbor not in color:
                color[neighbor] = GRAY
                stack.append((neighbor, 0))
            elif color[neighbor] == GRAY:
                return True
        else:
            color[node] = BLACK
            stack.pop()
    return False


def _has_cycle(reachable: set[str], tasks: Mapping[str, Mapping[str, object]]) -> bool:
    """Return True if the reachable subgraph contains a cycle."""
    adj = _build_adj(reachable, tasks)
    return any(_dfs_cycle(adj, s) for s in reachable)


def _row_has_missing(row: Mapping[str, object], tasks: Mapping[str, object]) -> bool:
    """Return True if *row* references a task id not in *tasks*."""
    for dep in _gather_edges(row):
        if dep not in tasks:
            return True
    for gate in row.get("gates", []):
        if isinstance(gate, str) and gate.startswith("done:"):
            other = gate.removeprefix("done:")
            if other not in tasks:
                return True
    return False


def _has_missing_deps(reachable: set[str], tasks: Mapping[str, Mapping[str, object]]) -> bool:
    """Return True if any reachable task references a missing id."""
    return any(_row_has_missing(tasks[tid], tasks) for tid in reachable)


def _validate_input(
    parent: str,
    children: tuple[str, str],
    tasks: Mapping[str, Mapping[str, object]],
) -> bool:
    """Validate all inputs; return True if valid, False if malformed."""
    valid = isinstance(children, tuple) and len(children) == 2
    if valid:
        child1, child2 = children
        valid = (
            _valid_id(parent)
            and _valid_id(child1)
            and _valid_id(child2)
            and parent not in (child1, child2)
            and child1 != child2
            and isinstance(tasks, Mapping)
            and child1 in tasks
            and child2 in tasks
            and _is_valid_row(tasks[child1])
            and _is_valid_row(tasks[child2])
        )
    return valid


def split_waits(
    parent: str,
    children: tuple[str, str],
    tasks: Mapping[str, Mapping[str, object]],
) -> bool:
    """Check if installing *parent* split into *children* creates waiting conditions.

    Returns True if installing parent -> two children would make any child wait on
    the parent, on a missing id, or on a dependency cycle. Also True if a direct or
    indirect dependent of the parent reachable from the parent through its new
    children has a cycle. Follows ``depends_on``, ``replaced_by`` and
    ``done:<task>`` gates as edges. Ignores non-done gate tokens. A second child
    may depend on the first. A cycle in a disconnected component is irrelevant.
    Validates reachable rows only.

    Returns True for malformed input, wrong id, missing or duplicate child,
    parent among children, malformed list or non-mapping, invalid gate.
    Returns False for a clean reachable DAG.

    Args:
        parent: The parent task id.
        children: A two-element tuple of proposed child task ids.
        tasks: A snapshot mapping task ids to their row dicts.

    Returns:
        True if the split would cause waiting; False if clean.
    """
    if not _validate_input(parent, children, tasks):
        return True

    reachable = _collect_reachable(children, tasks)
    if reachable is None:
        return True
    if parent in reachable:
        return True
    if _has_missing_deps(reachable, tasks):
        return True
    return _has_cycle(reachable, tasks)
