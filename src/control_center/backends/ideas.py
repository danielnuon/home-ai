"""The idea chat on ``aiplatform.jobs.idea_sessions`` (spec v2 §14): Brain's real ``Ideas``.

Wiring builds the ``IdeaSessions`` with the local planner model, the ``aivault`` note writer and
the request writer; this adapter only turns sessions into ``IdeaView`` and errors into Brain's
backend errors, so the routes stay free of rules.
"""

from typing import NoReturn

from aiplatform.jobs.idea_sessions import IdeaSession, IdeaSessions
from control_center.contract.ideas import IdeaList, IdeaView


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def to_view(session: IdeaSession) -> IdeaView:
    """The view of one session.

    ``IdeaView(id, idea, state, turns=[IdeaTurnView(role, text) ...], rounds_left=
    idea_chat.rounds_left(session.turns), framed, note_rel, request_rel)``.

    Args:
        session: The stored session.

    Returns:
        The view.
    """
    _ = session
    _not_written("ia1-session-ideas")


class SessionIdeas:
    """``Ideas`` over an ``IdeaSessions``.

    Every method calls the same-named ``IdeaSessions`` method and returns :func:`to_view` of
    the result. ``KeyError`` becomes ``NotFoundError("No such idea.")``. ``ValueError`` from a
    state rule (the session's state doesn't allow the action, or blank text) becomes
    ``ConflictError`` with the original message; ``ValueError`` from reading a planner reply
    (no numbered question, an unreadable frame) becomes ``RefusedError("The planner's reply
    couldn't be read. Try again.")``. To tell them apart, this class checks the session's state
    and the text itself before calling, and treats any ``ValueError`` after those checks as a
    reply error. Other exceptions propagate.
    """

    def __init__(self, sessions: IdeaSessions) -> None:
        """Keep the session store.

        Args:
            sessions: The wired state machine.
        """
        self._sessions = sessions

    def recent(self) -> IdeaList:
        """The newest ``IDEAS_SHOWN`` conversations; the title is ``idea_title`` of the idea."""
        raise NotImplementedError("written by queue task ia2-session-recent")

    def revise(self, idea_id: str, text: str) -> IdeaView:
        """Add the Owner's change to a framed idea and frame it again."""
        raise NotImplementedError("written by queue task ia2-session-recent")

    def start(self, text: str) -> IdeaView:
        """Open a conversation."""
        _ = text
        _not_written("ia1-session-ideas")

    def get(self, idea_id: str) -> IdeaView:
        """One conversation."""
        _ = idea_id
        _not_written("ia1-session-ideas")

    def answer(self, idea_id: str, text: str) -> IdeaView:
        """Add an answer."""
        _ = idea_id, text
        _not_written("ia1-session-ideas")

    def frame(self, idea_id: str) -> IdeaView:
        """Frame now."""
        _ = idea_id
        _not_written("ia1-session-ideas")

    def confirm(self, idea_id: str) -> IdeaView:
        """Write the request."""
        _ = idea_id
        _not_written("ia1-session-ideas")
