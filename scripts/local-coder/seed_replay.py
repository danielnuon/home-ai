"""Create an anonymous local review item for each seeded regression.

Builds an Item whose prompt asks the reviewer to identify the changed line
that introduces a defect in a diff patch.  The scorer rewards catching any
of the expected defect lines and penalises each distinct false-positive line.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from aiplatform.inference.selector.suites import Item

type Scorer = Callable[[str], float]


def _valid_source_lines(patch: str) -> set[int]:
    """Return 1-based line numbers of ``+``/``-`` lines inside hunks."""
    result: set[int] = set()
    in_hunk = False
    for idx, line in enumerate(patch.splitlines(), start=1):
        if line.startswith("@@"):
            in_hunk = True
            continue
        if in_hunk:
            if line.startswith(("+", "-")):
                result.add(idx)
            elif line.startswith("\\"):
                continue
            elif not line.startswith(" "):
                in_hunk = False
    return result


def _validate_number(number: int) -> None:
    """Raise if *number* is not a positive plain int."""
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ValueError("number must be a positive plain int")


def _validate_targets(targets: frozenset[int], valid: set[int], max_line: int) -> None:
    """Raise if any target is out of range or not a source line."""
    for t in targets:
        if not isinstance(t, int) or isinstance(t, bool):
            raise ValueError(f"target {t} is not a valid int")
        if t < 1 or t > max_line:
            raise ValueError(f"target {t} is out of range (1..{max_line})")
        if t not in valid:
            raise ValueError(f"target {t} is not a ``+`` or ``-`` source line after a hunk")


def _build_prompt(patch: str) -> str:
    """Build the review prompt with numbered diff lines."""
    numbered_lines: list[str] = []
    for idx, line in enumerate(patch.splitlines(), start=1):
        numbered_lines.append(f"{idx}: {line}")
    numbered_patch = "\n".join(numbered_lines)
    return (
        f"Review the following diff patch and identify the changed line that "
        f"introduces a defect as line N, including a deleted line when "
        f"appropriate.\n\n{numbered_patch}"
    )


def _make_scorer(targets: frozenset[int]) -> Scorer:
    """Return a scorer for the seeded review."""

    def score(output: str) -> float:
        found: set[int] = set()
        for m in re.finditer(r"\bline (\d+)", output, re.IGNORECASE):
            val = m.group(1)
            try:
                line_num = int(val)
            except (ValueError, OverflowError):
                continue
            found.add(line_num)

        caught = len(found & targets)
        if caught == 0:
            return 0.0

        false_alarms = len(found - targets)
        return max(0.0, 1.0 - 0.25 * false_alarms)

    return score


def review_item(number: int, patch: str, targets: frozenset[int]) -> Item:
    """Build a review item for a seeded regression diff.

    Args:
        number: A positive integer identifying this review item.
        patch: The full diff text (PATCH TEXT) to be reviewed.
        targets: A frozenset of 1-based line numbers in *patch* that are
            acceptable defect locations (only ``+`` or ``-`` source lines
            after a hunk header).

    Returns:
        An ``Item`` with id ``review-<number>`` and a prompt asking the
        reviewer to identify the changed line that introduces a defect.

    Raises:
        ValueError: If *number* is not a positive plain int (bool rejected),
            *patch* is empty, *targets* is empty, any target is out of range,
            or any target is a header or unchanged line.
    """
    _validate_number(number)
    if not patch:
        raise ValueError("patch must not be empty")
    if not targets:
        raise ValueError("targets must not be empty")

    valid = _valid_source_lines(patch)
    max_line = len(patch.splitlines())
    _validate_targets(targets, valid, max_line)

    prompt = _build_prompt(patch)
    scorer = _make_scorer(targets)

    return Item(id=f"review-{number}", prompt=prompt, score=scorer)


def review_suite(
    cases: Iterable[tuple[str, str, frozenset[int]]],
) -> tuple[list[Item], dict[str, str]]:
    """Build a suite of review items from seeded regression cases.

    Args:
        cases: An iterable of (fixture_id, patch_text, target_line_numbers)
            tuples. Each fixture_id must be a non-blank string, each patch
            must be non-empty, and target_line_numbers must be a valid
            frozenset of positive ints.

    Returns:
        A tuple of (items, mapping) where *items* is the list of built
        ``Item`` objects in the supplied order, and *mapping* is a private
        dict mapping each opaque ``Item.id`` to its original fixture_id.

    Raises:
        ValueError: If *cases* is empty, any fixture_id is blank, any
            fixture_id is repeated, or any patch text is duplicated exactly.
    """
    cases_list = list(cases)
    if not cases_list:
        raise ValueError("suite must not be empty")

    seen_ids: set[str] = set()
    seen_patches: set[str] = set()
    items: list[Item] = []
    mapping: dict[str, str] = {}

    for idx, (fixture_id, patch, targets) in enumerate(cases_list, start=1):
        if not fixture_id.strip():
            raise ValueError("fixture_id must not be blank")
        if fixture_id in seen_ids:
            raise ValueError(f"duplicate fixture_id: {fixture_id}")
        seen_ids.add(fixture_id)
        if patch in seen_patches:
            raise ValueError(f"duplicate patch text for fixture_id: {fixture_id}")
        seen_patches.add(patch)

        item = review_item(idx, patch, targets)
        items.append(item)
        mapping[item.id] = fixture_id

    return items, mapping
