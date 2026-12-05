"""Render the daily brief as Markdown (spec 20.13)."""

from aiplatform.personal.brief import Brief


def render(brief: Brief) -> str:
    """Return the brief as Markdown.

    Args:
        brief: The collected brief.

    Returns:
        The Markdown text.
    """
    raise NotImplementedError
