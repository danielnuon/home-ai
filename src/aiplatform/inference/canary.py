"""Canary score: summarize five synthetic public replay scores for a canary.

Spec v2 §4.4 (canary). Pure measurement — no I/O, no side effects.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence


def _validate_expected(expected: Sequence[str]) -> list[str]:
    """Validate and normalize the expected ids sequence.

    Returns a list of stripped, deduplicated ids.
    Raises ValueError on any malformed input.
    """
    if isinstance(expected, bool):
        raise ValueError("expected must not be a bool")
    if not isinstance(expected, Sequence) or isinstance(expected, str):
        raise ValueError("expected must be a sequence of strings")
    if len(expected) == 0:
        raise ValueError("expected must not be empty")
    if len(expected) != 5:
        raise ValueError("expected must contain exactly 5 ids")

    seen: set[str] = set()
    ids: list[str] = []
    for eid in expected:
        if isinstance(eid, bool):
            raise ValueError("expected ids must not be bools")
        if not isinstance(eid, str):
            raise ValueError("expected ids must be strings")
        stripped = eid.strip()
        if stripped == "":
            raise ValueError("expected ids must not be blank")
        if stripped in seen:
            raise ValueError(f"duplicate expected id: {stripped}")
        seen.add(stripped)
        ids.append(stripped)
    return ids


def _validate_baseline(baseline: int) -> None:
    """Validate the baseline integer."""
    if isinstance(baseline, bool):
        raise ValueError("baseline must not be a bool")
    if not isinstance(baseline, int):
        raise ValueError("baseline must be an int")
    if not (0 <= baseline <= 100):
        raise ValueError("baseline must be 0..100")


def _collect_results(
    results: Iterable[tuple[str, int]],
    expected_ids: set[str],
) -> tuple[dict[str, int], set[str]]:
    """Collect and validate result tuples into a score dict.

    Raises ValueError on any malformed input.
    """
    scores: dict[str, int] = {}
    seen: set[str] = set()
    for item in results:
        if not isinstance(item, tuple) or len(item) != 2:
            raise ValueError("each result must be a (str, int) tuple")
        task_id, score = item
        if isinstance(task_id, bool):
            raise ValueError("result task_id must not be a bool")
        if not isinstance(task_id, str):
            raise ValueError("result task_id must be a string")
        if isinstance(score, bool):
            raise ValueError("result score must not be a bool")
        if not isinstance(score, int):
            raise ValueError("result score must be an int")
        if not (0 <= score <= 100):
            raise ValueError("result score must be 0..100")
        stripped_id = task_id.strip()
        if stripped_id == "":
            raise ValueError("result task_id must not be blank")
        if stripped_id in seen:
            raise ValueError(f"duplicate result id: {stripped_id}")
        seen.add(stripped_id)
        scores[stripped_id] = score
    return scores, seen


def canary_score(
    expected: Sequence[str],
    results: Iterable[tuple[str, int]],
    baseline: int,
) -> tuple[float, bool]:
    """Summarize five synthetic public replay scores for a canary.

    Args:
        expected: Five preselected public task ids.
        results: One-shot iterable of (task_id, score) pairs, 0..100.
        baseline: Integer baseline 0..100.

    Returns:
        A tuple of (mean_score, dropped). *dropped* is True when the
        sum of scores is strictly less than 5 * (baseline - 10).

    Raises:
        ValueError: If *expected* is empty, not a sequence, contains
            booleans, duplicates, blank strings, or whitespace-only
            ids.  Also raised when *results* has missing, extra,
            duplicate, or out-of-range entries.
    """
    ids = _validate_expected(expected)
    _validate_baseline(baseline)
    scores, seen_results = _collect_results(results, set(ids))

    missing = [eid for eid in ids if eid not in scores]
    if missing:
        raise ValueError(f"missing result ids: {missing}")
    extra = [eid for eid in seen_results if eid not in set(ids)]
    if extra:
        raise ValueError(f"extra result ids: {extra}")

    total = sum(scores[eid] for eid in ids)
    mean_score = total / 5
    dropped = total < 5 * (baseline - 10)

    return (mean_score, dropped)
