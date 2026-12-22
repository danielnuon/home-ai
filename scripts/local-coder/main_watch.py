"""Watch the main branch for an uninterrupted red window since the last green commit.

Pure reducer on already-normalized first-parent history (newest first).  Each row is
a full lowercase 40-hex commit id, its first-parent id (empty only for the root),
and an aggregate CI state of exactly ``green``, ``red`` or ``pending``.
"""

from collections.abc import Iterable

_VALID_STATES = frozenset(("green", "red", "pending"))
_HEX = frozenset("0123456789abcdef")
_ALL_ZERO = "0" * 40


def _is_valid_sha(s: str) -> bool:
    """Return True when *s* is a non-zero 40-char lowercase hex digest."""
    return len(s) == 40 and all(c in _HEX for c in s) and s != _ALL_ZERO


def _validate_digest(cid: str, parent: str) -> None:
    """Validate commit and parent digests."""
    if cid == _ALL_ZERO:
        raise ValueError(f"All-zero commit id: {cid!r}")
    if not _is_valid_sha(cid):
        raise ValueError(f"Bad commit id: {cid!r}")
    if parent == _ALL_ZERO:
        raise ValueError(f"All-zero parent id: {parent!r}")
    if parent != "" and (len(parent) != 40 or not all(c in _HEX for c in parent)):
        raise ValueError(f"Bad parent id: {parent!r}")


def _validate_state(state: str) -> None:
    """Validate the CI state is known."""
    if state not in _VALID_STATES:
        raise ValueError(f"Unknown state: {state!r}")


def _validate_rows(rows: list[tuple[str, str, str]]) -> None:
    """Validate every row: digests, states, chain, duplicates, self-parent."""
    seen: set[str] = set()
    prev_parent: str | None = None
    for cid, parent, state in rows:
        _validate_digest(cid, parent)
        _validate_state(state)
        if cid in seen:
            raise ValueError(f"Duplicate commit id: {cid!r}")
        seen.add(cid)
        if parent == cid:
            raise ValueError(f"Self-parent at {cid!r}")
        if prev_parent is not None and cid != prev_parent:
            raise ValueError(f"Chain break at {cid!r}: expected parent {prev_parent!r}")
        if parent != "" and parent in seen:
            raise ValueError(f"Reference to newer row: {parent!r} at {cid!r}")
        prev_parent = parent


def _find_nearest_green(rows: list[tuple[str, str, str]]) -> int | None:
    """Return the index of the first green commit (newest first), or None."""
    for idx, (_, _, state) in enumerate(rows):
        if state == "green":
            return idx
    return None


def _has_pending_in_window(rows: list[tuple[str, str, str]], stop: int) -> bool:
    """Return True when any row before *stop* has state ``pending``."""
    return any(rows[idx][2] == "pending" for idx in range(stop))


def _collect_reds(rows: list[tuple[str, str, str]], stop: int) -> tuple[str, ...] | None:
    """Collect red SHAs before *stop*, oldest first; None if any gap."""
    red_shas: list[str] = []
    for idx in range(stop):
        if rows[idx][2] == "red":
            red_shas.append(rows[idx][0])
        else:
            return None
    return tuple(reversed(red_shas)) if red_shas else ()


def since_last_green(history: Iterable[tuple[str, str, str]], head: str) -> tuple[str, ...] | None:
    """Identify an uninterrupted failed main window for revert review.

    Walks *history* (newest first) and validates the chain.  Returns the consecutive
    red SHAs newer than the nearest green commit, **oldest first**, suitable for
    ``merge_policy.revert_plan``.

    Args:
        history: Iterable of (commit_id, first_parent_id, ci_state) tuples, newest first.
        head: The expected head commit SHA.

    Returns:
        A tuple of red SHAs (oldest first) since the last green, or ``()`` when the
        head itself is green, or ``None`` when the window is broken (missing green,
        pending in the window, head mismatch, etc.).

    Raises:
        ValueError: On any validation failure — bad digest, unknown state, duplicate
            or missing id, self-parent, or a reference back to a newer row.
    """
    rows = list(history)
    if not rows:
        return None
    _validate_rows(rows)
    if rows[0][0] != head:
        return None
    green_idx = _find_nearest_green(rows)
    if green_idx is None:
        return None
    if _has_pending_in_window(rows, green_idx):
        return None
    if rows[0][2] == "green":
        return ()
    return _collect_reds(rows, green_idx)


def response(
    history: Iterable[tuple[str, str, str]],
    head: str,
    factory: set[str],
) -> tuple[str, tuple[str, ...]]:
    """Decide what to do with the main branch given CI history and factory ownership.

    Calls :func:`since_last_green` once (including its validation).  When no reliable
    window exists returns ``("pause", ())``.  When the head is green returns
    ``("healthy", ())``.  On red, calls the real :func:`merge_policy.revert_plan` and
    returns ``("pause", ())`` on alert, else ``("propose", tuple(shas))`` in
    newest-first order.  Always propagates invalid evidence.  Never mutates *history*
    or *factory*.

    Args:
        history: Iterable of (commit_id, first_parent_id, ci_state) tuples, newest first.
        head: The expected head commit SHA.
        factory: Set of commit SHAs owned by the factory.

    Returns:
        A tuple of (action, shas) where action is one of ``"pause"``, ``"healthy"``,
        or ``"propose"`` and *shas* is a tuple of commit SHAs.

    Raises:
        ValueError: On any validation failure in the history chain.
    """
    window = since_last_green(history, head)
    if window is None:
        return ("pause", ())
    if window == ():
        return ("healthy", ())
    # window is a tuple of red SHAs (oldest first)
    import merge_policy

    shas, alert = merge_policy.revert_plan(window, factory)
    if alert:
        return ("pause", ())
    return ("propose", tuple(shas))
