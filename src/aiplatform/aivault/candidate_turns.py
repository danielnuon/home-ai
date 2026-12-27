"""Rotate crowded pages so the same twelve notes do not stay hidden.

When a rule has more notes than it can show each turn, the notes cycle through
pages.  If every rule is saturated at once (total on current pages exceeds
MAX_CANDIDATES), rotate each current slice left so that notes which were
hidden on earlier turns now appear, rather than always returning the same
first page.
"""

from __future__ import annotations

from collections.abc import Sequence

from aiplatform.aivault import candidates


def choose(found: Sequence[candidates.Candidate], turn: int) -> list[candidates.Candidate]:
    """Return the chosen candidates, rotating pages when saturation occurs.

    Groups *found* by ``candidates.RULES`` in original encounter order.  For
    each non-empty group it computes the number of pages and selects the
    current page for *turn*.  If the total number of notes on all current
    pages is at most ``MAX_CANDIDATES`` the result is simply
    ``candidates.pick(found, turn)``.  Otherwise each current slice is
    rotated left by *cycle* modulo its length so that hidden notes make room.

    Args:
        found: All candidates from :func:`candidates.find`, mixed classes.
        turn: A non-negative integer that increments each run.

    Returns:
        The chosen candidates, at most ``MAX_CANDIDATES``.
    """
    per_rule = candidates.PER_RULE
    max_candidates = candidates.MAX_CANDIDATES

    # Group candidates by rule, preserving original encounter order within
    # each rule.
    groups: dict[str, list[candidates.Candidate]] = {}
    for rule in candidates.RULES:
        groups[rule] = []
    for one in found:
        groups.setdefault(one.rule, []).append(one)

    # For each non-empty group compute page_count and the current slice.
    current_slices: list[list[candidates.Candidate]] = []
    for rule in candidates.RULES:
        group = groups[rule]
        if not group:
            continue
        page_count = (len(group) + per_rule - 1) // per_rule
        cycle, page = divmod(turn, page_count)
        start = page * per_rule
        current_slices.append(group[start : start + per_rule])

    total_on_pages = sum(len(s) for s in current_slices)

    if total_on_pages <= max_candidates:
        return candidates.pick(found, turn)

    # Rotate each current slice left by cycle modulo its length, preserving
    # other positions in a copy of the group.
    rotated_groups: list[list[candidates.Candidate]] = []
    idx = 0
    for rule in candidates.RULES:
        group = groups[rule]
        if not group:
            rotated_groups.append(list(group))
            continue
        page_count = (len(group) + per_rule - 1) // per_rule
        cycle, page = divmod(turn, page_count)
        start = page * per_rule
        slice_ = group[start : start + per_rule]
        if slice_:
            shift = cycle % len(slice_)
            rotated_slice = list(slice_[shift:] + slice_[:shift])
        else:
            rotated_slice = []
        # Build a copy of the group with the rotated slice in place.
        rotated_group = list(group)
        rotated_group[start : start + per_rule] = rotated_slice
        rotated_groups.append(rotated_group)
        idx += 1

    # Concatenate groups in rule order and pass to pick.
    rotated_found: list[candidates.Candidate] = []
    for grp in rotated_groups:
        rotated_found.extend(grp)
    return candidates.pick(rotated_found, turn)
