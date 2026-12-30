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
        if not item:
            raise ValueError("blank item id")
        if sha in seen_sha:
            raise ValueError(f"duplicate commit SHA {sha}")
        if item in seen_item:
            raise ValueError(f"duplicate item id {item}")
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
