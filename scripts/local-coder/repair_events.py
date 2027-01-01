"""Rebuild repair budgets from a minimal queue event record.

Reads trusted intervention rows and validates their structure, returning
immutable tuples of (child, task) edges and (task, action_id, kind) records.
"""

import re
from collections.abc import Iterable, Mapping
from typing import Any

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_HEX_RE = re.compile(r"^[0-9a-f]{32}$")
_VALID_KINDS = frozenset({"repair_spec", "split", "retry", "backoff"})
_ALL_ZERO = "0" * 32


def _validate_id(value: object) -> str:
    """Validate a string id field."""
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ValueError("invalid repair events") from None
    return value


def _validate_action_id(value: object) -> str:
    """Validate the action_id hex field."""
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value) or value == _ALL_ZERO:
        raise ValueError("invalid repair events") from None
    return value


def _validate_kind(value: object) -> str:
    """Validate the kind enum field."""
    if not isinstance(value, str) or value not in _VALID_KINDS:
        raise ValueError("invalid repair events") from None
    return value


def _validate_list(children: object) -> list[Any]:
    """Validate that children is a list."""
    if not isinstance(children, list):
        raise ValueError("invalid repair events") from None
    return children


def _validate_no_children(children: list[Any]) -> list[Any]:
    """Validate retry/backoff have zero children."""
    if len(children) != 0:
        raise ValueError("invalid repair events") from None
    return children


def _validate_one_child(
    children: list[Any],
    task: str,
    child_to_action: dict[str, str],
    action_id: str,
) -> list[Any]:
    """Validate repair_spec has exactly one valid child."""
    if len(children) != 1:
        raise ValueError("invalid repair events") from None
    _check_child(children[0], task, child_to_action)
    child_to_action[children[0]] = action_id
    return children


def _validate_two_children(
    children: list[Any],
    task: str,
    child_to_action: dict[str, str],
    action_id: str,
) -> list[Any]:
    """Validate split has exactly two distinct valid children."""
    if len(children) != 2:
        raise ValueError("invalid repair events") from None
    if children[0] == children[1]:
        raise ValueError("invalid repair events") from None
    _check_child(children[0], task, child_to_action)
    _check_child(children[1], task, child_to_action)
    child_to_action[children[0]] = action_id
    child_to_action[children[1]] = action_id
    return children


def _check_child(child: object, task: str, child_to_action: dict[str, str]) -> None:
    """Check a single child id is valid and not already claimed."""
    if not isinstance(child, str):
        raise ValueError("invalid repair events") from None
    if not _ID_RE.fullmatch(child):
        raise ValueError("invalid repair events") from None
    if child == task:
        raise ValueError("invalid repair events") from None
    if child in child_to_action:
        raise ValueError("invalid repair events") from None


def _process_row(
    row: object,
    seen_action_ids: dict[str, tuple[str, str, tuple[str, ...]]],
    child_to_action: dict[str, str],
    edges: list[tuple[str, str]],
    actions: list[tuple[str, str, str]],
) -> None:
    """Process a single row and append to edges/actions lists."""
    if not isinstance(row, Mapping):
        raise ValueError("invalid repair events") from None
    if set(row.keys()) != {"task", "action_id", "kind", "children"}:
        raise ValueError("invalid repair events") from None

    task = _validate_id(row["task"])
    action_id = _validate_action_id(row["action_id"])
    kind = _validate_kind(row["kind"])
    children = _validate_list(row["children"])

    if action_id in seen_action_ids:
        stored = seen_action_ids[action_id]
        if (task, kind, tuple(children)) != stored:
            raise ValueError("invalid repair events") from None
        return
    seen_action_ids[action_id] = (task, kind, tuple(children))

    if kind in ("retry", "backoff"):
        children = _validate_no_children(children)
    elif kind == "repair_spec":
        children = _validate_one_child(
            children,
            task,
            child_to_action,
            action_id,
        )
    elif kind == "split":
        children = _validate_two_children(
            children,
            task,
            child_to_action,
            action_id,
        )

    for child in children:
        edges.append((child, task))
    actions.append((task, action_id, kind))


def repair_history(
    rows: Iterable[Mapping[str, object]],
) -> tuple[tuple[tuple[str, str], ...], tuple[tuple[str, str, str], ...]]:
    """Rebuild repair budgets from a minimal queue event record.

    Each row must be a mapping with exactly the fields ``task``, ``action_id``,
    ``kind`` and ``children``.  The function validates every constraint and
    returns a pair of immutable tuples in first-seen order.

    Args:
        rows: An iterable of mapping rows describing repair events.

    Returns:
        A pair ``(edges, actions)`` where ``edges`` is a tuple of
        ``(child, task)`` tuples and ``actions`` is a tuple of
        ``(task, action_id, kind)`` tuples, both in first-seen order.

    Raises:
        ValueError: If any row is invalid, has the wrong shape, contains
            duplicate or unhashable values, or violates any constraint.
    """
    edges: list[tuple[str, str]] = []
    actions: list[tuple[str, str, str]] = []
    seen_action_ids: dict[str, tuple[str, str, tuple[str, ...]]] = {}
    child_to_action: dict[str, str] = {}

    if isinstance(rows, (str, bytes, Mapping)):
        raise ValueError("invalid repair events") from None

    try:
        iterator = iter(rows)
    except TypeError:
        raise ValueError("invalid repair events") from None

    for row in iterator:
        _process_row(row, seen_action_ids, child_to_action, edges, actions)

    return tuple(edges), tuple(actions)
