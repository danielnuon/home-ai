"""Repair feedback utilities for step-limit retry summaries."""

from __future__ import annotations


def retry_summary(steps: int | None, touched: int | None, *, checks_started: bool) -> str:
    """Build a retry summary from bounded progress facts.

    Validates inputs strictly and returns exactly three lines with no trailing
    newline. Used by the runner to append context after its existing feedback.

    Args:
        steps: Total steps used in the prior attempt, or None for unknown.
            Must be a non-negative int (not bool) up to 1_000_000 inclusive.
        touched: Number of files touched in the prior attempt, or None.
            Must be a non-negative int (not bool) up to 1_000_000 inclusive.
        checks_started: Whether checks were started in the prior attempt.

    Returns:
        A three-line summary string with no trailing newline.

    Raises:
        ValueError: If any input is invalid.
    """
    if not isinstance(checks_started, bool):
        raise ValueError("invalid retry summary") from None

    for val in (steps, touched):
        if val is not None:
            if isinstance(val, bool) or not isinstance(val, int):
                raise ValueError("invalid retry summary") from None
            if val < 0 or val > 1_000_000:
                raise ValueError("invalid retry summary") from None

    steps_str = str(steps) if steps is not None else "unknown"
    touched_str = str(touched) if touched is not None else "unknown"

    checks_line = "Checks started. Run them again." if checks_started else "Checks did not start."

    return (
        f"Previous step limit. Steps used: {steps_str}. Files touched: {touched_str}.\n"
        f"{checks_line}\n"
        "Inspect the current files. Finish the Do list and run every check before submitting."
    )
