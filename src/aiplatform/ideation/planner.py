"""Planner stubs for Pipeline A ideation (spec 16).

Provides a framing function for ideas and a promotion function that
produces request text for the F3 planner.
"""

from typing import NoReturn

from aiplatform.ideation.ideas import Idea


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def frame_spec(idea: Idea) -> str:
    """Frame an idea note as a planner job.

    Returns the framing note's text without writing any file.

    Args:
        idea: The idea to frame.

    Returns:
        The framing note text.
    """
    _not_written("ma4-ideation-frame-spec")
