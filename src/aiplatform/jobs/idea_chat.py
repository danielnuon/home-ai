"""Idea chat: the planner asks clarifying questions before framing.

The Owner writes a loose idea in Brain. The planner persona asks at most three
clarifying questions per round, for at most three rounds. The Owner may answer,
or say "frame it" at any time. The idea is then framed with the existing
``aiplatform.jobs.idea_frame.framing_messages`` and ``frame_draft`` (queued
tasks ii1 and ii2). It is saved as an internal vault note ``type: idea``
through the aivault client (never by opening vault files), and shown to the
Owner. The Owner confirms it, which writes a factory request
``queue/work/<wi>/request.md`` (spec v2 §9.3.1 step 1), or keeps editing.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

MAX_QUESTIONS = 3
"""Maximum number of clarifying questions per round."""

MAX_ROUNDS = 3
"""Maximum number of question rounds."""


@dataclass
class IdeaTurn:
    """One turn in the idea conversation.

    Attributes:
        role: The speaker, either "owner" or "planner".
        text: The message text.
    """

    role: str
    text: str


def question_messages(idea_text: str, turns: Sequence[IdeaTurn]) -> list[dict[str, str]]:
    """Build the system and user messages that ask for at most MAX_QUESTIONS numbered questions.

    The idea and the answers are passed as untrusted JSON data, and tools and
    promotion are forbidden.

    Args:
        idea_text: The Owner's loose idea text.
        turns: The conversation turns so far.

    Returns:
        A list of message dicts with "role" and "content" keys.
    """
    _not_written("ic2-question-messages")


def parse_questions(reply: str) -> list[str]:
    """Return at most MAX_QUESTIONS numbered lines from the reply.

    Raises:
        ValueError: When there are no numbered questions in the reply.
    """
    _not_written("ic3-parse-questions")


def wants_frame(text: str) -> bool:
    """True when the text is "frame it" (any case or spacing).

    Args:
        text: The Owner's reply text.

    Returns:
        True if the text matches "frame it" ignoring case and whitespace.
    """
    _not_written("ic4-wants-frame")


def request_text(framed: str, idea_id: str) -> str:
    """Render ``request.md``: a heading, the idea id and the framed text.

    Raises:
        ValueError: On a blank field.
    """
    _not_written("ic5-request-text")


def _not_written(task_id: str) -> Any:
    """Placeholder for a function body to be written by task ``task_id``."""
    raise NotImplementedError(f"Function body not written yet. Task: {task_id}")
