"""The readiness rubric and evidence grades (spec 16.4, 16.6).

Pure functions. IDEA-1 scores ten dimensions 0-3 before requesting G1. Pass [DEFAULT]: no
dimension below ``MIN_DIMENSION``, a total of at least ``MIN_TOTAL``, and every high-impact
assumption at ``REQUIRED_GRADE`` or better unless the Owner accepted the risk in writing.
"""

from dataclasses import dataclass

DIMENSIONS: tuple[str, ...] = (
    "problem_clarity",
    "users",
    "solution_coherence",
    "technical_feasibility",
    "cost_and_resourcing",
    "operations",
    "legal_and_compliance",
    "risks",
    "success_metrics",
    "scope",
)
"""The ten rubric dimensions, in the order of 16.6."""

MAX_SCORE = 3
"""Each dimension scores 0 to this."""

MIN_DIMENSION = 2
"""No dimension may score below this [DEFAULT]."""

MIN_TOTAL = 24
"""The total must reach this, out of 30 [DEFAULT]."""

GRADES: tuple[str, ...] = ("E0", "E1", "E2", "E3")
"""Evidence grades, weakest first (16.4)."""

REQUIRED_GRADE = "E2"
"""The grade every high-impact assumption needs unless the Owner accepts the risk (16.6)."""

IMPACTS: tuple[str, ...] = ("low", "medium", "high")
"""``assumptions.impact`` values."""


class RubricError(ValueError):
    """Scores or an assumption that do not fit the rubric."""


@dataclass(frozen=True)
class Assumption:
    """What the rubric needs from one ``assumptions`` row."""

    id: str
    impact: str
    grade: str
    accepted_by_owner: bool


@dataclass(frozen=True)
class Readiness:
    """The rubric's verdict. ``reasons`` names every failed rule, empty when ``passes``."""

    passes: bool
    total: int
    min_dimension: int
    reasons: tuple[str, ...]


def check_scores(scores: dict[str, int]) -> dict[str, int]:
    """Validate a full set of rubric scores and return them in ``DIMENSIONS`` order.

    Args:
        scores: One score per dimension.

    Returns:
        A new dict with exactly the keys of ``DIMENSIONS``, in that order.

    Raises:
        RubricError: A dimension is missing or unknown, or a score is not an ``int`` (``bool``
            counts as not an int) from 0 to ``MAX_SCORE``.
    """
    unknown = sorted(set(scores) - set(DIMENSIONS))
    missing = [name for name in DIMENSIONS if name not in scores]
    if unknown or missing:
        raise RubricError(f"unknown dimensions {unknown}, missing {missing}")
    for name in DIMENSIONS:
        value = scores[name]
        if type(value) is not int or not 0 <= value <= MAX_SCORE:
            raise RubricError(f"{name} must be a whole number from 0 to {MAX_SCORE}")
    return {name: scores[name] for name in DIMENSIONS}


def grade_at_least(grade: str, required: str) -> bool:
    """Whether evidence ``grade`` is ``required`` or stronger.

    Args:
        grade: One of ``GRADES``.
        required: One of ``GRADES``.

    Returns:
        True when ``grade`` is not weaker than ``required``.

    Raises:
        RubricError: Either grade is unknown.
    """
    if grade not in GRADES or required not in GRADES:
        raise RubricError(f"unknown evidence grade in {grade!r}, {required!r}")
    return GRADES.index(grade) >= GRADES.index(required)


def readiness(scores: dict[str, int], assumptions: list[Assumption]) -> Readiness:
    """Score an idea against the rubric's pass rules (16.6).

    Reasons, in this order, one per failing rule or assumption:
    ``"<dimension> scored <n>, below 2"`` per low dimension in ``DIMENSIONS`` order,
    ``"total <t> is below 24"``, then ``"<id> is high impact at <grade>"`` per unaccepted
    high-impact assumption below ``REQUIRED_GRADE``, in the order given.

    Args:
        scores: Rubric scores, checked with ``check_scores``.
        assumptions: The idea's assumptions.

    Returns:
        The verdict.

    Raises:
        RubricError: An assumption's impact is unknown.
    """  # noqa: DOC502 also from check_scores and grade_at_least
    checked = check_scores(scores)
    reasons = [
        f"{name} scored {value}, below {MIN_DIMENSION}"
        for name, value in checked.items()
        if value < MIN_DIMENSION
    ]
    total = sum(checked.values())
    if total < MIN_TOTAL:
        reasons.append(f"total {total} is below {MIN_TOTAL}")
    for item in assumptions:
        if item.impact not in IMPACTS:
            raise RubricError(f"{item.id} has unknown impact {item.impact!r}")
        weak = not grade_at_least(item.grade, REQUIRED_GRADE)
        if item.impact == "high" and weak and not item.accepted_by_owner:
            reasons.append(f"{item.id} is high impact at {item.grade}")
    return Readiness(
        passes=not reasons, total=total, min_dimension=min(checked.values()), reasons=tuple(reasons)
    )
