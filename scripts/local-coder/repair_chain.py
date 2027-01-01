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


def _materialize_links(links: Iterable[tuple[str, str]], error_msg: str) -> list[tuple[str, str]]:
    """Materialize links and reject invalid containers.

    Rejects None, int, str, bytes, and mapping types.  Accepts
    general one-pass iterables of tuples, empty lists and tuples.

    Raises:
        ValueError: If *links* is not a valid iterable container.
    """
    if links is None:
        raise ValueError(error_msg) from None
    if isinstance(links, (str, bytes)):
        raise ValueError(error_msg) from None
    if isinstance(links, dict):
        raise ValueError(error_msg) from None
    if isinstance(links, int):
        raise ValueError(error_msg) from None
    try:
        return list(links)
    except TypeError:
        raise ValueError(error_msg) from None


def _validate_links(links: list[tuple[str, str]]) -> dict[str, str]:
    """Validate links and build the parent map.

    Raises:
        ValueError: If any link has wrong shape or type, any id is invalid,
            a parent conflict exists, or a self-loop exists.
    """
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
    return parent_map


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


def _build_root_lookup(
    parent_map: dict[str, str],
) -> dict[str, str]:
    """Resolve every id in parent_map to its root using iterative walk with memoization.

    Returns:
        A mapping from every id seen in *parent_map* to its root task id.
    """
    root_lookup: dict[str, str] = {}
    for node in parent_map:
        if node in root_lookup:
            continue
        path: list[str] = []
        current = node
        while current in parent_map and current not in root_lookup:
            path.append(current)
            current = parent_map[current]
        root = root_lookup.get(current, current)
        for p in path:
            root_lookup[p] = root
    return root_lookup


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

    # Materialize links and validate container type
    links_list = _materialize_links(links, "invalid repair chain")

    # Validate links and build parent map
    parent_map = _validate_links(links_list)

    # Detect cycles anywhere in the parent map
    _detect_cycles(parent_map)

    # Resolve every id to its root with iterative walk and memoization
    root_lookup = _build_root_lookup(parent_map)

    # Identity fallback for valid ids that have no links
    if task in root_lookup:
        return root_lookup[task]
    return task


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
    # Validate the task id
    if not isinstance(task, str):
        raise ValueError("invalid repair chain") from None
    _validate_id(task)

    # Validate links once and resolve all roots in a single pass
    links_list = _materialize_links(links, "invalid repair chain")
    parent_map = _validate_links(links_list)
    _detect_cycles(parent_map)
    root_lookup = _build_root_lookup(parent_map)

    # Find the lineage root for the current task (identity fallback)
    root = root_lookup.get(task, task)

    # Materialize actions and validate container type
    actions_list = _materialize_links(actions, "invalid repair history")

    # Convert each action to its lineage root and deduplicate
    seen: set[tuple[str, str, str]] = set()
    root_events: list[tuple[str, str, str]] = []
    for action in actions_list:
        if not isinstance(action, tuple) or len(action) != 3:
            raise ValueError("invalid repair history") from None
        task_id, action_id, kind = action
        if not isinstance(task_id, str) or not isinstance(action_id, str):
            raise ValueError("invalid repair history") from None
        if not isinstance(kind, str):
            raise ValueError("invalid repair history") from None
        event_root = root_lookup.get(task_id, task_id)
        event_key = (event_root, action_id, kind)
        if event_key not in seen:
            seen.add(event_key)
            root_events.append(event_key)

    # Call repair_path.proposal with the chosen root and deduplicated events
    return _repair_path_proposal(root, cause, second_failure=second_failure, events=root_events)
