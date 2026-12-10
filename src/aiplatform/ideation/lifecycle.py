"""The fixed state sequence of Pipeline A, ideation (spec 16.2, 16.3, 16.6).

Pure data and functions: no database, no clock. ``ideas`` applies them to ``tasks.db``.

- Main path: CAPTURED, FRAMED, EXPLORED, ANALYZED, CHALLENGED, SYNTHESIZED, READY_FOR_REVIEW,
  APPROVED_FOR_DEV. Side exits PIVOTED (back to FRAMED), PARKED and KILLED; EXPERIMENTING loops
  from SYNTHESIZED back to ANALYZED at most ``MAX_EXPERIMENT_LOOPS`` times (16.3 I6).
- The Owner's checkpoints (16.3): the restatement and data class at CAPTURED, the frame at
  FRAMED, the options to analyze at EXPLORED, IG1 (direction) at SYNTHESIZED and G1 (scope and
  handoff) at READY_FOR_REVIEW. IG1 and G1 are class P approvals.
"""

MAIN_PATH: tuple[str, ...] = (
    "CAPTURED",
    "FRAMED",
    "EXPLORED",
    "ANALYZED",
    "CHALLENGED",
    "SYNTHESIZED",
    "READY_FOR_REVIEW",
    "APPROVED_FOR_DEV",
)
"""Every main-path state in order (16.2)."""

SIDE_STATES: tuple[str, ...] = ("EXPERIMENTING", "PIVOTED", "PARKED", "KILLED")
"""States off the main path (16.2)."""

STATES: tuple[str, ...] = MAIN_PATH + SIDE_STATES
"""Every idea state."""

CLOSED: frozenset[str] = frozenset({"APPROVED_FOR_DEV", "KILLED"})
"""States nothing leaves. A PARKED idea can be resumed, so it is not closed."""

ADVANCE: dict[str, str] = {
    "CAPTURED": "FRAMED",
    "FRAMED": "EXPLORED",
    "EXPLORED": "ANALYZED",
    "ANALYZED": "CHALLENGED",
    "CHALLENGED": "SYNTHESIZED",
    "SYNTHESIZED": "READY_FOR_REVIEW",
    "EXPERIMENTING": "ANALYZED",
    "PIVOTED": "FRAMED",
}
"""The state an ordinary step forward reaches, once its output is stored (16.3)."""

CHECKPOINTS: frozenset[str] = frozenset({"CAPTURED", "FRAMED", "EXPLORED"})
"""States the Owner must confirm before the idea leaves them (16.3 I0, I1, I2)."""

DIRECTION_GATE = "IG1"
"""The Owner's direction decision at SYNTHESIZED (16.3 I5)."""

HANDOFF_GATE = "G1"
"""The Owner's scope and handoff approval at READY_FOR_REVIEW (16.3 I8)."""

DECISIONS: dict[str, str] = {
    "go": "SYNTHESIZED",
    "experiment": "EXPERIMENTING",
    "pivot": "PIVOTED",
    "park": "PARKED",
    "kill": "KILLED",
}
"""IG1 outcomes and the state each leads to; ``go`` stays until the package is stored."""

MAX_EXPERIMENT_LOOPS = 3
"""Experiment loops before a forced decision (16.3 I6)."""

DATA_CLASSES: tuple[str, ...] = ("public", "internal", "restricted")
"""Lowest to highest; once confirmed an idea's class may only move right."""

DEFAULT_DATA_CLASS = "restricted"
"""New ideas start restricted, like new workspaces (16.9)."""

IDEA_FOLDER = "docs/product/ideas/{slug}/"
"""Where every idea output is stored (16.8)."""

SLUG_PATTERN = r"[a-z0-9][a-z0-9-]{0,62}"
"""An idea slug: lower-case letters, digits and hyphens, so it is safe inside a path."""


class IdeaStateError(ValueError):
    """The state is unknown, closed, or the move is not allowed from it."""


def next_state(state: str) -> str:
    """The state an ordinary step forward from ``state`` reaches.

    Args:
        state: The idea's current state.

    Returns:
        The next state.

    Raises:
        IdeaStateError: ``state`` is unknown, closed, PARKED or READY_FOR_REVIEW (left only by
            a decision or approval).
    """
    if state not in ADVANCE:
        raise IdeaStateError(f"no ordinary step forward from {state!r}")
    return ADVANCE[state]


def lowers(old: str, new: str) -> bool:
    """Whether a data class change from ``old`` to ``new`` lowers it."""
    return DATA_CLASSES.index(new) < DATA_CLASSES.index(old)


def evidence_in_folder(slug: str, evidence_path: str) -> bool:
    """Whether ``evidence_path`` is a file path inside the idea's ``docs/product/ideas/<slug>/``."""
    prefix = IDEA_FOLDER.format(slug=slug)
    parts = evidence_path.split("/")
    return (
        evidence_path.startswith(prefix)
        and len(evidence_path) > len(prefix)
        and ".." not in parts
        and "." not in parts
        and "" not in parts[4:]
        and "\\" not in evidence_path
    )
