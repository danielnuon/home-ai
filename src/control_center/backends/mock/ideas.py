"""The idea chat on canned planner replies, for development and tests.

On the installed Brain this class is never real (it lives in the mock package), so the idea
chat stays "Not built yet" until ``SessionIdeas`` over the local planner replaces it.
"""

from typing import NoReturn

from aiplatform.jobs.idea_sessions import idea_title
from control_center.contract.ideas import IDEAS_SHOWN, IdeaList, IdeaRow, IdeaView

MOCK_QUESTIONS = ("Who is it for?", "What does done look like?", "What must it never do?")
"""The canned planner questions, asked in this order each round."""
MOCK_FRAMED = (
    "## Problem\n\nA made-up problem.\n\n## Assumptions and tests\n\n1. A made-up assumption.\n"
    "   Test: a made-up test.\n\n## Recommendation\n\nTry it.\n"
)
"""The canned framed body."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


class MockIdeas:
    r"""In-memory ideas with ids ``idea-mock-1``, ``idea-mock-2``, ... in creation order.

    Follows the ``Ideas`` protocol with the same rules as ``SessionIdeas``: ``start`` adds one
    planner turn holding :data:`MOCK_QUESTIONS` as ``"1. ...\n2. ...\n3. ..."``; ``answer``
    adds an owner turn, then frames when the text is "frame it" (``idea_chat.wants_frame``) or
    three planner turns exist, else adds another planner turn; ``frame`` sets state
    ``"framed"``, ``framed`` to :data:`MOCK_FRAMED` and ``note_rel`` to
    ``"drafts/<id>.md"``; ``confirm`` sets ``"confirmed"`` and ``request_rel`` to
    ``"requests/<id>.md"``. ``rounds_left`` is ``idea_chat.rounds_left`` of the turns.
    Unknown ids raise ``NotFoundError``; answering a non-asking idea, framing a confirmed one or
    confirming a non-framed one raises ``ConflictError``.
    """

    def __init__(self) -> None:
        """Start with no ideas."""
        self._ideas: dict[str, IdeaView] = {}

    def recent(self) -> IdeaList:
        """The newest ``IDEAS_SHOWN`` conversations, newest first."""
        newest = list(reversed(self._ideas.values()))[:IDEAS_SHOWN]
        rows = [IdeaRow(id=i.id, title=idea_title(i.idea), state=i.state) for i in newest]
        return IdeaList(ideas=rows)

    def revise(self, idea_id: str, text: str) -> IdeaView:
        """Add the framed text and the change as turns, and frame with the canned body again."""
        raise NotImplementedError("written by queue task im2-mock-revise")

    def start(self, text: str) -> IdeaView:
        """Open a conversation with the canned questions."""
        _ = text
        _not_written("im1-mock-ideas")

    def get(self, idea_id: str) -> IdeaView:
        """One conversation."""
        _ = idea_id
        _not_written("im1-mock-ideas")

    def answer(self, idea_id: str, text: str) -> IdeaView:
        """Add an answer; ask again or frame."""
        _ = idea_id, text
        _not_written("im1-mock-ideas")

    def frame(self, idea_id: str) -> IdeaView:
        """Frame with the canned body."""
        _ = idea_id
        _not_written("im1-mock-ideas")

    def confirm(self, idea_id: str) -> IdeaView:
        """Mark confirmed with a made-up request path."""
        _ = idea_id
        _not_written("im1-mock-ideas")
