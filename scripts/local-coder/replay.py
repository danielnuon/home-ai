"""Summarize a candidate on a frozen public replay set.

Pure computation with no I/O. The caller supplies normalized public rows only,
never reads queues or logs.
"""

from __future__ import annotations

import math

from aiplatform.inference.selector.bench import Card
from aiplatform.inference.selector.candidates import Candidate
from aiplatform.inference.selector.suites import Item, Solver, SuiteResult, run_suite


def _validate_verdict(verdict: object) -> str:
    """Validate the verdict field.

    Args:
        verdict: The verdict value from a row.

    Returns:
        The validated verdict string.

    Raises:
        ValueError: If verdict is not one of the allowed values.
    """
    if verdict not in ("approved", "changes", "parked"):
        raise ValueError(f"Invalid verdict: {verdict!r}")
    return verdict


def _validate_merged(merged: object) -> bool:
    """Validate the merged field is exactly bool.

    Args:
        merged: The merged value from a row.

    Returns:
        The validated merged bool.

    Raises:
        ValueError: If merged is not a bool.
    """
    if not isinstance(merged, bool):
        raise ValueError(f"merged must be bool, got {type(merged).__name__}")
    return merged


def _validate_review_fixes(review_fixes: object) -> int:
    """Validate review_fixes is a non-negative int.

    Args:
        review_fixes: The review_fixes value from a row.

    Returns:
        The validated review_fixes int.

    Raises:
        ValueError: If review_fixes is not a non-negative int.
    """
    if isinstance(review_fixes, bool) or not isinstance(review_fixes, int):
        raise ValueError(
            f"review_fixes must be non-negative int, got {type(review_fixes).__name__}"
        )
    if review_fixes < 0:
        raise ValueError(f"review_fixes must be non-negative, got {review_fixes}")
    return review_fixes


def _validate_minutes(minutes: object) -> float:
    """Validate minutes is a finite non-negative number.

    Args:
        minutes: The minutes value from a row.

    Returns:
        The validated minutes as float.

    Raises:
        ValueError: If minutes is not a finite non-negative number.
    """
    if isinstance(minutes, bool):
        raise ValueError("minutes must be number, got bool")
    if not isinstance(minutes, (int, float)):
        raise ValueError(f"minutes must be number, got {type(minutes).__name__}")
    if minutes < 0:
        raise ValueError(f"minutes must be non-negative, got {minutes}")
    if not math.isfinite(minutes):
        raise ValueError(f"minutes must be finite, got {minutes}")
    return float(minutes)


def _validate_row(row: dict[str, object]) -> tuple[str, bool, int, float]:
    """Validate a single replay row and return its fields.

    Args:
        row: A dict with verdict, merged, review_fixes, minutes.

    Returns:
        Tuple of (verdict, merged, review_fixes, minutes).

    Raises:
        ValueError: If any field is missing or invalid.
    """
    for key in ("verdict", "merged", "review_fixes", "minutes"):
        if key not in row:
            raise ValueError(f"Missing field: {key}")

    return (
        _validate_verdict(row["verdict"]),
        _validate_merged(row["merged"]),
        _validate_review_fixes(row["review_fixes"]),
        _validate_minutes(row["minutes"]),
    )


def score(results: list[dict[str, object]]) -> dict[str, float]:
    """Score a list of normalized replay rows.

    Each row must contain:
        verdict: one of "approved", "changes", "parked"
        merged: bool
        review_fixes: non-negative int
        minutes: finite non-negative int or float

    Args:
        results: List of normalized public row dicts.

    Returns:
        A dict with keys ``accepted``, ``review_fixes``, and ``minutes``.
        ``accepted`` is the fraction of rows that are approved, merged,
        and have zero review fixes. ``review_fixes`` is the fraction of
        rows with at least one review fix. ``minutes`` is the total time.

    Raises:
        ValueError: If any row is missing a required field or has an
            invalid value (e.g. a bool where a number is expected).
    """
    if not results:
        return {"accepted": 0.0, "review_fixes": 0.0, "minutes": 0.0}

    total = len(results)
    accepted_count = 0
    fix_count = 0
    total_minutes: float = 0.0

    for row in results:
        verdict, merged, review_fixes, minutes = _validate_row(row)

        if verdict == "approved" and merged and review_fixes == 0:
            accepted_count += 1
        if review_fixes > 0:
            fix_count += 1
        total_minutes += minutes

    return {
        "accepted": accepted_count / total,
        "review_fixes": fix_count / total,
        "minutes": total_minutes,
    }


def _validate_ids(mapping: dict[str, dict[str, object]], name: str) -> None:
    """Validate that all keys in *mapping* are nonblank strings.

    Args:
        mapping: The mapping to validate.
        name: The name to use in error messages.

    Raises:
        ValueError: If any key is blank after stripping.
    """
    for k in mapping:
        if not k.strip():
            raise ValueError(f"{name} id must not be blank")


def choose_cli(
    baseline: dict[str, dict[str, object]],
    candidate: dict[str, dict[str, object]],
) -> str:
    """Choose between baseline and candidate CLIs on five public tasks.

    Each mapping has task id to one validated score row per rp1.
    Requires identical sets of exactly five nonblank ids or raises
    ValueError. Uses score to validate both sets and counts a task
    only if approved, merged and without review fixes. Switches to
    "opencode" only if it accepts at least one more task and the
    TOTAL review_fixes count is no higher. Otherwise returns
    "mini-swe-agent".

    Args:
        baseline: Mapping of task id to score row dicts.
        candidate: Mapping of task id to score row dicts.

    Returns:
        "opencode" if candidate is strictly better, else "mini-swe-agent".

    Raises:
        ValueError: If either mapping has fewer or more than five ids,
            if the id sets differ, or if any row is invalid.
    """
    _validate_ids(baseline, "baseline")
    _validate_ids(candidate, "candidate")

    baseline_ids = set(baseline)
    candidate_ids = set(candidate)

    if len(baseline_ids) != 5:
        raise ValueError(f"baseline must have exactly 5 ids, got {len(baseline_ids)}")
    if len(candidate_ids) != 5:
        raise ValueError(f"candidate must have exactly 5 ids, got {len(candidate_ids)}")
    if baseline_ids != candidate_ids:
        raise ValueError(
            f"id sets must match: baseline={sorted(baseline_ids)}, "
            f"candidate={sorted(candidate_ids)}"
        )

    baseline_accepted = 0
    baseline_fixes = 0
    candidate_accepted = 0
    candidate_fixes = 0

    for task_id in baseline_ids:
        b_row = baseline[task_id]
        c_row = candidate[task_id]

        b_verdict, b_merged, b_fixes, _ = _validate_row(b_row)
        c_verdict, c_merged, c_fixes, _ = _validate_row(c_row)

        if b_verdict == "approved" and b_merged and b_fixes == 0:
            baseline_accepted += 1
        if c_verdict == "approved" and c_merged and c_fixes == 0:
            candidate_accepted += 1

        baseline_fixes += b_fixes
        candidate_fixes += c_fixes

    if candidate_accepted > baseline_accepted and candidate_fixes <= baseline_fixes:
        return "opencode"
    return "mini-swe-agent"


def review_choice(
    cards: list[Card],
    catalog: dict[str, Candidate],
    coder_origin: str,
) -> str | None:
    """Choose a qualified independent REVIEW candidate.

    Uses the selector's eligible() to get ranked REVIEW cards, then picks the
    first card whose catalog entry has a nonempty family_of_origin that differs
    from coder_origin (after stripping and casefolding).  If none qualify,
    returns "qwen3.6-27b" only when that candidate appears in the qualified
    list.  Otherwise returns None.

    Args:
        cards: Benchmark cards supplied by the caller (benchmarked and admitted).
        catalog: Mapping of candidate name to Candidate objects.
        coder_origin: The origin to exclude from selection.

    Returns:
        The chosen candidate name, or "qwen3.6-27b" as fallback, or None.

    Raises:
        ValueError: If coder_origin is blank or a REVIEW card references a
            catalog entry that is missing.
    """
    from aiplatform.inference.families import Family
    from aiplatform.inference.selector.plan import eligible

    if not coder_origin.strip():
        raise ValueError("coder_origin must not be blank")

    for card in cards:
        if card.family != Family.REVIEW:
            continue
        if card.candidate not in catalog:
            raise ValueError(f"missing catalog entry for REVIEW card candidate {card.candidate!r}")

    qualified = eligible(cards, catalog, Family.REVIEW)

    if not qualified:
        return None

    for card in qualified:
        entry = catalog[card.candidate]
        origin = entry.family_of_origin.strip().casefold()
        if origin and origin != coder_origin.strip().casefold():
            return card.candidate

    if "qwen3.6-27b" in catalog and any(card.candidate == "qwen3.6-27b" for card in qualified):
        return "qwen3.6-27b"

    return None


def run_review(items: list[Item], solve: Solver) -> SuiteResult:
    """Score a solver on a review suite.

    Validates that *items* is non-empty and has unique, non-empty ``id``
    values, then delegates to :func:`run_suite` with a single attempt.

    Args:
        items: The review items to score.
        solve: A callable that returns the model's output for an item
            and attempt number.

    Returns:
        The :class:`SuiteResult` from running the suite.

    Raises:
        ValueError: If *items* is empty, contains duplicate ids, or
            contains an empty ``id``.
    """
    if not items:
        raise ValueError("items must not be empty")

    ids = [item.id for item in items]
    for item_id in ids:
        if not item_id:
            raise ValueError("item id must not be empty")
    if len(ids) != len(set(ids)):
        raise ValueError("item ids must be unique")

    return run_suite(items, solve, attempts=(1,))
