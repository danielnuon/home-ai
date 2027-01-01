"""The idea chat on ``aiplatform.jobs.idea_sessions`` (spec v2 §14): Brain's real ``Ideas``.

Wiring builds the ``IdeaSessions`` with the local planner model, the ``aivault`` note writer and
the request writer; this adapter only turns sessions into ``IdeaView`` and errors into Brain's
backend errors, so the routes stay free of rules.
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import cast
from urllib.parse import urlsplit

from aiplatform.jobs import idea_chat
from aiplatform.jobs.idea_check import IdeaCheck, IdeaChecks, plan_digest
from aiplatform.jobs.idea_sessions import IdeaSession, IdeaSessions, idea_title
from aiplatform.pipeline_engine.lead_web import DOWN
from aiplatform.web_lookup import service
from aiplatform.web_lookup.rounds import DaemonRefused, NothingToLookUp
from control_center.backends.errors import ConflictError, NotFoundError, RefusedError
from control_center.contract import ideas as contract
from control_center.contract.ideas import (
    IdeaCheckView,
    IdeaCovered,
    IdeaList,
    IdeaNeed,
    IdeaPoint,
    IdeaRole,
    IdeaSource,
    IdeaState,
    IdeaTurnView,
    IdeaVerdict,
    IdeaView,
)


def check_view(check: IdeaCheck, framed: str) -> IdeaCheckView:
    """What the Owner sees of a check of the plan ``framed``, or of an earlier one.

    Args:
        check: The stored check.
        framed: The present plan.

    Returns:
        The view.
    """
    sites = [(urlsplit(url).hostname or "").removeprefix("www.") for url in check.urls]
    return IdeaCheckView(
        verdict=cast(IdeaVerdict, check.verdict),
        needs=[
            IdeaNeed(text=n.text, covered=cast(IdeaCovered, n.covered), source=n.source)
            for n in check.needs
        ],
        answer=check.answers[-1] if check.answers else "",
        points=[IdeaPoint(text=text, source=source) for text, source in check.points],
        sources=[
            IdeaSource(number=number, site=site, url=url)
            for number, (site, url) in enumerate(zip(sites, check.urls, strict=True), start=1)
        ],
        searched=list(check.searched),
        ignored=check.ignored,
        earlier_plan=check.plan != plan_digest(framed),
    )


def to_view(session: IdeaSession, check: IdeaCheck | None = None) -> IdeaView:
    """The view of one session.

    ``IdeaView(id, idea, state, turns=[IdeaTurnView(role, text) ...], rounds_left=
    idea_chat.rounds_left(session.turns), framed, note_rel, request_rel, check)``.

    Args:
        session: The stored session.
        check: Its last web check.

    Returns:
        The view.
    """
    turns = [IdeaTurnView(role=cast(IdeaRole, t.role), text=t.text) for t in session.turns]
    return IdeaView(
        id=session.id,
        idea=session.idea,
        state=cast(IdeaState, session.state),
        turns=turns,
        rounds_left=idea_chat.rounds_left(session.turns),
        framed=session.framed,
        note_rel=session.note_rel,
        request_rel=session.request_rel,
        check=check_view(check, session.framed) if check else None,
    )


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

    One change runs at a time: a planner call takes up to a minute, and a second tap or a phone
    that sends again would read the same old session and lose the first change. The second one gets
    ``ConflictError``. Reading is never held up.
    """

    def __init__(self, sessions: IdeaSessions, checks: IdeaChecks | None = None) -> None:
        """Keep the session store.

        Args:
            sessions: The wired state machine.
            checks: The web checks; None where there is no web.
        """
        self._sessions = sessions
        self._checks = checks
        self._changing = threading.Lock()

    @contextmanager
    def _one_change(self) -> Iterator[None]:
        """Hold off a second change until this one is saved."""
        if not self._changing.acquire(blocking=False):
            raise ConflictError("Spark is still working on your last message. Wait a moment.")
        try:
            yield
        finally:
            self._changing.release()

    def _view(self, session: IdeaSession) -> IdeaView:
        """The session with its last web check."""
        return to_view(session, self._checks.get(session.id) if self._checks else None)

    def _stored(self, idea_id: str) -> IdeaSession:
        """The stored session; a damaged file is a plain message, not a crash.

        Args:
            idea_id: The conversation.

        Returns:
            The session.

        Raises:
            ConflictError: The file can't be read.
        """
        try:
            return self._sessions.get(idea_id)
        except (OSError, ValueError):
            raise ConflictError("This idea's file is damaged and can't be opened.") from None

    def recent(self) -> IdeaList:
        """The newest ``IDEAS_SHOWN`` conversations; the title is ``idea_title`` of the idea."""
        sessions = self._sessions.recent(contract.IDEAS_SHOWN)
        ideas = [
            contract.IdeaRow(
                id=s.id,
                title=idea_title(s.idea),
                state=cast(IdeaState, s.state),
            )
            for s in sessions
        ]
        return contract.IdeaList(ideas=ideas)

    def revise(self, idea_id: str, text: str) -> IdeaView:
        """Add the Owner's change to a framed idea and frame it again."""
        with self._one_change():
            if not text.strip():
                raise ConflictError("text is blank")
            try:
                session = self._stored(idea_id)
            except KeyError:
                raise NotFoundError("No such idea.") from None
            if session.state != "framed":
                raise ConflictError("session is not framed")
            try:
                session = self._sessions.revise(idea_id, text)
            except ValueError:
                raise RefusedError("The planner's reply couldn't be read. Try again.") from None
            return self._view(session)

    def start(self, text: str) -> IdeaView:
        """Open a conversation."""
        with self._one_change():
            if not text.strip():
                raise ConflictError("idea is blank")
            try:
                session = self._sessions.start(text)
            except KeyError:
                raise NotFoundError("No such idea.") from None
            except ValueError:
                raise RefusedError("The planner's reply couldn't be read. Try again.") from None
            return self._view(session)

    def get(self, idea_id: str) -> IdeaView:
        """One conversation."""
        try:
            session = self._stored(idea_id)
        except KeyError:
            raise NotFoundError("No such idea.") from None
        return self._view(session)

    def answer(self, idea_id: str, text: str) -> IdeaView:
        """Add an answer."""
        with self._one_change():
            if not text.strip():
                raise ConflictError("text is blank")
            try:
                session = self._stored(idea_id)
            except KeyError:
                raise NotFoundError("No such idea.") from None
            if session.state != "asking":
                raise ConflictError("session is not asking")
            try:
                session = self._sessions.answer(idea_id, text)
            except ValueError:
                raise RefusedError("The planner's reply couldn't be read. Try again.") from None
            return self._view(session)

    def frame(self, idea_id: str) -> IdeaView:
        """Frame now."""
        with self._one_change():
            try:
                session = self._stored(idea_id)
            except KeyError:
                raise NotFoundError("No such idea.") from None
            if session.state == "confirmed":
                raise ConflictError("session is confirmed")
            try:
                session = self._sessions.frame(idea_id)
            except ValueError:
                raise RefusedError("The planner's reply couldn't be read. Try again.") from None
            return self._view(session)

    def confirm(self, idea_id: str) -> IdeaView:
        """Write the request."""
        with self._one_change():
            try:
                session = self._stored(idea_id)
            except KeyError:
                raise NotFoundError("No such idea.") from None
            if session.state != "framed":
                raise ConflictError("session is not framed")
            try:
                session = self._sessions.confirm(idea_id)
            except ValueError:
                raise RefusedError("The planner's reply couldn't be read. Try again.") from None
            return self._view(session)

    def check(self, idea_id: str) -> IdeaView:
        """Look the idea up on the web. A refusal says what was sent, if anything was."""
        with self._one_change():
            try:
                session = self._stored(idea_id)
            except KeyError:
                raise NotFoundError("No such idea.") from None
            if session.state != "framed":
                raise ConflictError("session is not framed")
            if self._checks is None:
                raise ConflictError(service.MESSAGES["off"])
            try:
                self._checks.run(session)
            except NothingToLookUp:
                raise RefusedError("Spark couldn't turn this idea into a search.") from None
            except DaemonRefused as refused:
                sent = f" It searched for: {'; '.join(refused.sent)}." if refused.sent else ""
                raise RefusedError(service.MESSAGES.get(refused.code, DOWN) + sent) from None
            except Exception:  # noqa: BLE001 the local model stopped; its error may quote text
                raise RefusedError("Spark couldn't finish the check. Try again.") from None
            return self._view(session)
