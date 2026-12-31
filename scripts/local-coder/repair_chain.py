"""Follow a repair or split chain back to its original task root."""

import re
from collections.abc import Iterable

from repair_path import proposal as _repair_path_proposal

_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}$")


def _validate_id(value: str) -> str:
    """Validate a task id matches the required pattern."""
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ValueError("invalid repair chain") from None
    return value


def _detect_cycles(parent_map: dict[str, str]) -> None:
    """Detect cycles anywhere in the parent map.

    Raises:
        ValueError: If any cycle is found.
    """
    resolved: set[str] = set()
    for start_node in parent_map:
        if start_node in resolved:
            continue
        chain: set[str] = set()
        current = start_node
        while current not in resolved and current in parent_map:
            if current in chain:
                raise ValueError("invalid repair chain") from None
            chain.add(current)
            current = parent_map[current]
        resolved.update(chain)


def lineage_root(task: str, links: Iterable[tuple[str, str]]) -> str:
    """Follow every repair and split back to its original task.

    Each tuple is ``(child, parent)`` for a repair or a split, never an
    ordinary prerequisite.  Follow to the oldest task.  Each split half
    shares the same parent.  Exact repeated edges are idempotent.  A task
    without an ancestor is its own root.

    Args:
        task: The starting task id to trace back from.
        links: An iterable of ``(child, parent)`` tuples describing the
            repair or split lineage.

    Returns:
        The root task id at the top of the lineage chain.

    Raises:
        ValueError: If *task* is not a valid id, any link has wrong shape
            or type, any id is invalid, a parent conflict exists, or a
            self-loop or cycle is detected anywhere in the chain.
    """
    if not isinstance(task, str):
        raise ValueError("invalid repair chain") from None
    _validate_id(task)

    # Validate all links, build parent map
    parent_map: dict[str, str] = {}
    for link in links:
        if not isinstance(link, tuple) or len(link) != 2:
            raise ValueError("invalid repair chain") from None
        child, parent = link
        if not isinstance(child, str) or not isinstance(parent, str):
            raise ValueError("invalid repair chain") from None
        _validate_id(child)
        _validate_id(parent)
        if child in parent_map and parent_map[child] != parent:
            raise ValueError("invalid repair chain") from None
        if child == parent:
            raise ValueError("invalid repair chain") from None
        parent_map[child] = parent

    _detect_cycles(parent_map)

    # Iterative traversal to find the root for the starting task
    visited: set[str] = set()
    current = task
    while current in parent_map:
        if current in visited:
            raise ValueError("invalid repair chain") from None
        visited.add(current)
        current = parent_map[current]

    return current


def family_action(
    task: str,
    cause: str,
    second_failure: bool,
    links: Iterable[tuple[str, str]],
    actions: Iterable[tuple[str, str, str]],
) -> str:
    """Apply one shared repair budget across split siblings.

    Converts each ``(task_id, action_id, kind)`` event to the
    lineage root of its task_id, then calls
    :func:`repair_path.proposal` with the chosen root, cause,
    second_failure, and the deduplicated stream of root events.

    Args:
        task: The current task id to trace back from.
        cause: The failure cause recorded by the queue.
        second_failure: Whether this is a second failure of certain causes.
        links: An iterable of ``(child, parent)`` tuples describing
            the repair or split lineage.
        actions: An iterable of ``(task_id, action_id, kind)`` tuples
            representing the full task lineage.

    Returns:
        An action name such as ``"retry_more_steps"``, ``"split"`` or
        ``"park"``.

    Raises:
        ValueError: If *task* is not a valid id, links contain invalid
            shape or type, any id is invalid, a parent conflict exists,
            a cycle is detected, actions contain malformed tuples,
            wrong types, or conflicting action kinds.
    """
    try:
        return _family_action_impl(task, cause, second_failure, links, actions)
    except ValueError:
        raise ValueError("invalid repair history") from None


def _family_action_impl(
    task: str,
    cause: str,
    second_failure: bool,
    links: Iterable[tuple[str, str]],
    actions: Iterable[tuple[str, str, str]],
) -> str:
    """Internal implementation of family_action."""
    # Materialize links once to allow multiple passes
    links_list = list(links)

    # Find the lineage root for the current task
    root = lineage_root(task, links_list)

    # Convert each action to its lineage root and deduplicate
    seen: set[tuple[str, str, str]] = set()
    root_events: list[tuple[str, str, str]] = []
    for action in actions:
        if not isinstance(action, tuple) or len(action) != 3:
            raise ValueError("invalid repair history") from None
        task_id, action_id, kind = action
        if not isinstance(task_id, str) or not isinstance(action_id, str):
            raise ValueError("invalid repair history") from None
        if not isinstance(kind, str):
            raise ValueError("invalid repair history") from None
        event_root = lineage_root(task_id, links_list)
        event_key = (event_root, action_id, kind)
        if event_key not in seen:
            seen.add(event_key)
            root_events.append(event_key)

    # Call repair_path.proposal with the chosen root and deduplicated events
    return _repair_path_proposal(root, cause, second_failure=second_failure, events=root_events)
