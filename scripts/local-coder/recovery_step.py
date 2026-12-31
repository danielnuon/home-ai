"""Recovery PR lifecycle state machine.

Pure state transition on pre-verified facts for a proposed recovery PR.
No effect or external action.
"""

import re

_VALID_PR_STATES = frozenset({"missing", "open", "closed", "merged"})
_VALID_CHECKS = frozenset({"pending", "failure", "success"})
_HEX_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_ZERO_SHA = "0" * 40


def next_action(
    *,
    head_matches: bool,
    tree_matches: bool,
    pr_state: str,
    check: str,
    merged_sha: str | None,
) -> str:
    """Decide the next action for a recovery PR based on verified facts.

    Args:
        head_matches: Whether the original main head still matches.
        tree_matches: Whether the tree is consistent (no mismatch).
        pr_state: The PR state; one of ``missing``, ``open``, ``closed``, ``merged``.
        check: The CI check status; one of ``pending``, ``failure``, ``success``.
        merged_sha: The SHA of the merged commit, or ``None``.

    Returns:
        One of ``park``, ``propose``, ``refresh``, ``wait``, ``ready``, ``record``.

    Raises:
        ValueError: If any argument is invalid, non-bool flags are given, or
            the merged_sha is inconsistent with pr_state.
    """
    _validate_args(head_matches, tree_matches, pr_state, check, merged_sha)
    return _compute(head_matches, tree_matches, pr_state, check, merged_sha)


def _validate_args(
    head_matches: bool,
    tree_matches: bool,
    pr_state: str,
    check: str,
    merged_sha: str | None,
) -> None:
    """Validate all arguments before computing the next action.

    Raises:
        ValueError: If any argument is invalid.
    """
    if not isinstance(head_matches, bool):
        raise ValueError("head_matches must be a bool")
    if not isinstance(tree_matches, bool):
        raise ValueError("tree_matches must be a bool")
    if not isinstance(pr_state, str):
        raise ValueError("pr_state must be a string")
    if pr_state not in _VALID_PR_STATES:
        raise ValueError(f"pr_state must be one of {_VALID_PR_STATES}")
    if not isinstance(check, str):
        raise ValueError("check must be a string")
    if check not in _VALID_CHECKS:
        raise ValueError(f"check must be one of {_VALID_CHECKS}")
    _validate_merged_sha(merged_sha, pr_state)


def _validate_merged_sha(merged_sha: str | None, pr_state: str) -> None:
    """Validate merged_sha is consistent with pr_state.

    Raises:
        ValueError: If merged_sha is invalid for the given pr_state.
    """
    if pr_state == "merged":
        if merged_sha is None:
            raise ValueError("merged_sha must be provided for merged PR")
        if not isinstance(merged_sha, str):
            raise ValueError("merged_sha must be a 40-char nonzero lowercase hex SHA")
        if not _HEX_SHA_RE.fullmatch(merged_sha) or merged_sha == _ZERO_SHA:
            raise ValueError("merged_sha must be a 40-char nonzero lowercase hex SHA")
    elif merged_sha is not None:
        raise ValueError("merged_sha must be None for non-merged PR")


def _compute(
    head_matches: bool,
    tree_matches: bool,
    pr_state: str,
    check: str,
    merged_sha: str | None,
) -> str:
    """Compute the next action from validated arguments.

    Returns:
        One of ``park``, ``propose``, ``refresh``, ``wait``, ``ready``, ``record``.
    """
    if not tree_matches:
        return "park"
    if pr_state == "merged":
        return "record"
    if not head_matches:
        return "refresh"
    if pr_state == "open":
        return _open_pr_action(check)
    if pr_state == "missing":
        return "propose"
    return "park"


def _open_pr_action(check: str) -> str:
    """Decide the action for an open PR based on its CI check.

    Args:
        check: The CI check status; one of ``pending``, ``failure``, ``success``.

    Returns:
        ``wait`` for pending, ``park`` for failure, ``ready`` for success.
    """
    if check == "pending":
        return "wait"
    if check == "failure":
        return "park"
    return "ready"
