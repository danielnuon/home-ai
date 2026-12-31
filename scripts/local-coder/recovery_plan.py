"""Recovery plan: propose merges to revert in an unbroken red main window.

Calls :func:`main_watch.response` on a one-shot newest-first history and
translates its action into a ``(action, items)`` pair suitable for the
integrator to approve.
"""

from __future__ import annotations

from collections.abc import Iterable

import main_watch
from merge_policy import MergeRecord


def recovery_plan(
    history: Iterable[tuple[str, str, str]],
    head: str,
    merges: Iterable[MergeRecord],
) -> tuple[str, tuple[tuple[str, str], ...]]:
    """Build a recovery proposal from CI history and merge records.

    Calls :func:`main_watch.response` to decide the action.  When the
    response is *healthy* or *pause* returns ``(action, ())``.  On
    *propose* returns ``(action, ((sha, item), ...))`` in the commit
    order **from the response** (newest first).

    The set of ``MergeRecord`` SHAs that have **not** already been
    reverted is passed to ``response`` as the factory so that only
    unreverted factory merges are considered for revert.

    Args:
        history: Iterable of ``(commit_id, first_parent_id, ci_state)``
            tuples, newest first.
        head: The expected head commit SHA.
        merges: Iterable of :class:`merge_policy.MergeRecord` objects.
            May be a generator.

    Returns:
        A ``(action, items)`` tuple where *action* is one of
        ``"healthy"``, ``"pause"``, or ``"propose"`` and *items* is
        a tuple of ``(sha, item)`` pairs in the order from the
        response.

    Raises:
        ValueError: If *merges* contains duplicate commit SHAs,
            duplicate item ids, a blank item id, or a non-boolean
            ``reverted`` flag. Propagates ``ValueError`` from bad
            history.
    """
    # Build lookup from merges; validate along the way.
    seen_sha: dict[str, MergeRecord] = {}
    seen_item: dict[str, MergeRecord] = {}
    for rec in merges:
        sha = rec.sha
        item = rec.item
        if not isinstance(rec.reverted, bool):
            raise ValueError("non-boolean reverted flag")
        if not isinstance(item, str) or not item.strip():
            raise ValueError("blank item id")
        if sha in seen_sha:
            raise ValueError("duplicate commit SHA")
        if item in seen_item:
            raise ValueError("duplicate item id")
        seen_sha[sha] = rec
        seen_item[item] = rec

    # Set of SHAs that have NOT already been reverted.
    unreverted = {rec.sha for rec in seen_sha.values() if not rec.reverted}

    action, shas = main_watch.response(history, head, unreverted)

    if action in ("healthy", "pause"):
        return (action, ())

    # action == "propose": return ((sha, item), ...) in response order
    items: tuple[tuple[str, str], ...] = tuple((sha, seen_sha[sha].item) for sha in shas)
    return (action, items)


_INVALID_COMMIT = "invalid commit digest"


def request_text(head: str, commits: Iterable[str]) -> tuple[str, str, str]:
    """Build public-safe metadata for a proposed revert.

    Args:
        head: The expected head commit SHA (40-char lowercase hex).
        commits: Iterable of commit SHAs, newest first. The first entry
            must equal *head*. May be a generator.

    Returns:
        A ``(branch, title, body)`` tuple for the proposed recovery.

    Raises:
        ValueError: If *commits* is empty, contains duplicates, contains
            entries that are not 40-character lowercase hex digests,
            contains all-zero digests, has a non-string member or a bool,
            or if the first entry does not equal *head*.
    """
    commits_list: list[str] = list(commits)
    if not commits_list:
        raise ValueError(_INVALID_COMMIT)
    if commits_list[0] != head:
        raise ValueError(_INVALID_COMMIT)
    seen: set[str] = set()
    for entry in commits_list:
        if isinstance(entry, bool) or not isinstance(entry, str):
            raise ValueError(_INVALID_COMMIT)
        if len(entry) != 40:
            raise ValueError(_INVALID_COMMIT)
        if not all(c in "0123456789abcdef" for c in entry):
            raise ValueError(_INVALID_COMMIT)
        if entry == "0" * 40:
            raise ValueError(_INVALID_COMMIT)
        if entry in seen:
            raise ValueError(_INVALID_COMMIT)
        seen.add(entry)
    branch = f"local/recover-{head}"
    title = f"Factory recovery for {head[:12]}"
    body_lines = ["Proposed rollback of factory commits"]
    for sha in commits_list:
        body_lines.append(f"- {sha}")
    body = "\n".join(body_lines) + "\n"
    return (branch, title, body)
