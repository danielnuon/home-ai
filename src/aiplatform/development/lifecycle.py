"""The fixed stage and gate sequence of Pipeline B (spec 17.3, 17.10, 17.17).

Pure data and functions: no database, no clock. ``work_items`` applies them to ``tasks.db``.

- R0 runs D0, D4, D5, D6 and merges; R1 and R2 run every stage in order (17.3).
- R2 is accepted only after Phase 13 (14.3), and R3 is never agent-executable (17.2).
- A stage with a gate cannot be left until that gate has passed on stored evidence (17.6 rule 7).
- No code before G4: implementation needs G4 for R1 and R2, and G1 for R0 (17.17).
"""

STAGES: tuple[str, ...] = ("D0", "D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10")
"""Every stage in pipeline order."""

R0_PATH: tuple[str, ...] = ("D0", "D4", "D5", "D6")
"""The only path without planning (17.3, decision 81)."""

GATE_AFTER: dict[str, str] = {
    "D0": "G1",
    "D1": "G2",
    "D2": "G3",
    "D3": "G4",
    "D5": "G5a",
    "D6": "G5b",
    "D7": "G6",
    "D8": "G7",
    "D10": "G8",
}
"""The gate that closes each stage; D4 and D9 have none (17.3)."""

GATES: tuple[str, ...] = tuple(GATE_AFTER.values())
"""Every work-item gate, in pipeline order."""

STAGE_LEAD: dict[str, str] = {
    "D0": "GOV-3",
    "D1": "PRD-3",
    "D2": "ARC-1",
    "D3": "QA-1",
    "D4": "ENG-1",
    "D5": "ENG-2",
    "D6": "QA-3",
    "D7": "QA-4",
    "D8": "REL-1",
    "D9": "ENG-2",
    "D10": "REL-2",
}
"""The role that leads each stage (17.3)."""

RISK_CLASSES: tuple[str, ...] = ("R0", "R1", "R2", "R3")
"""Lowest to highest; a started work item may only move right (17.3)."""

ACCEPTED_CLASSES: frozenset[str] = frozenset({"R0", "R1"})
"""Risk classes accepted until Phase 13 exits (14.3); R2 joins then, R3 never."""

WORK_ITEM_STATES: tuple[str, ...] = ("active", "blocked", "done", "cancelled")
"""``work_items.state`` values; ``paused`` is its own column."""

STAGE_STATUSES: tuple[str, ...] = ("running", "done", "returned")
"""``stages.status`` values: a stage row is ``returned`` when rework sends the item back."""

GATE_STATUSES: tuple[str, ...] = ("pending", "passed", "failed")
"""``gates.status`` values. Waivers never cover a gate itself (17.6 rule 8)."""

WIP_STAGES: frozenset[str] = frozenset({"D4", "D5", "D6", "D7"})
"""Stages that count against the per-product WIP limit (17.10)."""

WIP_LIMIT = 2
"""At most this many work items per product in ``WIP_STAGES`` at once [DEFAULT] (17.10)."""

MAX_REWORK = 3
"""Failed attempts at one gate before GOV-3 arbitrates (17.10)."""


class RiskClassError(ValueError):
    """The risk class is unknown, not yet accepted, or would be lowered."""


def path(risk_class: str) -> tuple[str, ...]:
    """The stages a work item of ``risk_class`` runs, in order.

    Args:
        risk_class: ``R0`` to ``R3``.

    Returns:
        ``R0_PATH`` for R0, every stage for R1 and R2.

    Raises:
        RiskClassError: The class is R3 or unknown.
    """
    if risk_class == "R0":
        return R0_PATH
    if risk_class in {"R1", "R2"}:
        return STAGES
    raise RiskClassError(f"{risk_class!r} is not agent-executable")


def next_stage(risk_class: str, current: str | None) -> str | None:
    """The stage after ``current`` on the class's path; the first stage when ``current`` is None.

    Args:
        risk_class: The work item's class.
        current: Its current stage, or None before D0.

    Returns:
        The next stage, or None after the last one.

    Raises:
        RiskClassError: The class has no path, or ``current`` is not on it.
    """
    stages = path(risk_class)
    if current is None:
        return stages[0]
    if current not in stages:
        raise RiskClassError(f"{current} is not on the {risk_class} path")
    index = stages.index(current) + 1
    return stages[index] if index < len(stages) else None


def implementation_gate(risk_class: str) -> str:
    """The gate that must have passed before any write outside ``docs/work/<WI>/`` (17.17).

    Args:
        risk_class: The work item's class.

    Returns:
        ``G1`` for R0 (it has no D1-D3), ``G4`` for R1 and R2.

    Raises:
        RiskClassError: The class has no path.
    """  # noqa: DOC502 raised by path()
    return "G1" if path(risk_class) == R0_PATH else "G4"


def may_raise(old: str, new: str) -> bool:
    """Whether a started work item may move from class ``old`` to ``new``: same or higher only."""
    return RISK_CLASSES.index(new) >= RISK_CLASSES.index(old)
