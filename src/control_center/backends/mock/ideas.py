"""The idea chat on canned planner replies, for development and tests.

On the installed Brain this class is never real (it lives in the mock package), so the idea
chat stays "Not built yet" until ``SessionIdeas`` over the local planner replaces it.
"""

from aiplatform.jobs.idea_chat import IdeaTurn, rounds_left, wants_frame
from aiplatform.jobs.idea_sessions import idea_title
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.contract.ideas import (
    IDEAS_SHOWN,
    IdeaCheckView,
    IdeaList,
    IdeaNeed,
    IdeaPoint,
    IdeaRow,
    IdeaSource,
    IdeaTurnView,
    IdeaView,
)

MOCK_QUESTIONS = ("Who is it for?", "What does done look like?", "What must it never do?")
"""The canned planner questions, asked in this order each round."""
MOCK_FRAMED = (
    "## Problem\n\nA made-up problem.\n\n## Assumptions and tests\n\n1. A made-up assumption.\n"
    "   Test: a made-up test.\n\n## Recommendation\n\nTry it.\n"
)
"""The canned framed body."""
MOCK_CHECK = IdeaCheckView(
    verdict="partly",
    needs=[
        IdeaNeed(text="Keeps a list of what is at home", covered="yes", source=1),
        IdeaNeed(text="Shows the list by shelf", covered="no", source=2),
        IdeaNeed(text="Opens in Brain", covered="silent", source=0),
    ],
    answer="Two made-up tools keep such a list.",
    points=[
        IdeaPoint(text="Made-up Pantry is free for one home.", source=1),
        IdeaPoint(text="Its users ask for a view by shelf.", source=2),
    ],
    sources=[
        IdeaSource(number=1, site="pantry.example", url="https://pantry.example/"),
        IdeaSource(number=2, site="reviews.example", url="https://reviews.example/pantry"),
    ],
    searched=["home pantry list app price complaints"],
    ignored=0,
)
"""The canned web check."""


def _to_idea_turn(t: IdeaTurnView) -> IdeaTurn:
    """Convert a stored turn to an IdeaTurn for idea_chat helpers."""
    return IdeaTurn(role=t.role, text=t.text)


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
        self._counter: int = 0

    def recent(self) -> IdeaList:
        """The newest ``IDEAS_SHOWN`` conversations, newest first."""
        newest = list(reversed(self._ideas.values()))[:IDEAS_SHOWN]
        rows = [IdeaRow(id=i.id, title=idea_title(i.idea), state=i.state) for i in newest]
        return IdeaList(ideas=rows)

    def revise(self, idea_id: str, text: str) -> IdeaView:
        """Add the framed text and the change as turns, and frame with the canned body again."""
        idea = self.get(idea_id)
        if idea.state != "framed":
            raise ConflictError(f"idea {idea_id} is not framed")
        if not text.strip():
            raise ConflictError("text is blank")
        planner_turn = IdeaTurnView(role="planner", text=idea.framed)
        owner_turn = IdeaTurnView(role="owner", text=text)
        new_turns = [*idea.turns, planner_turn, owner_turn]
        revised_view = idea.model_copy(
            update={
                "turns": new_turns,
                "framed": MOCK_FRAMED,
                "check": idea.check and idea.check.model_copy(update={"earlier_plan": True}),
                "rounds_left": rounds_left([_to_idea_turn(t) for t in new_turns]),
            }
        )
        self._ideas[idea_id] = revised_view
        return revised_view

    def _framed(self, idea: IdeaView, turns: list[IdeaTurnView]) -> IdeaView:
        """Store and return the framed view with the given turns."""
        framed_view = idea.model_copy(
            update={
                "state": "framed",
                "turns": turns,
                "framed": MOCK_FRAMED,
                "note_rel": f"drafts/{idea.id}.md",
            }
        )
        self._ideas[idea.id] = framed_view
        return framed_view

    def start(self, text: str) -> IdeaView:
        """Open a conversation with the canned questions."""
        self._counter += 1
        idea_id = f"idea-mock-{self._counter}"
        questions_text = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(MOCK_QUESTIONS))
        planner_turn = IdeaTurnView(role="planner", text=questions_text)
        idea_view = IdeaView(
            id=idea_id,
            idea=text,
            state="asking",
            turns=[planner_turn],
            rounds_left=rounds_left([_to_idea_turn(planner_turn)]),
            framed="",
            note_rel="",
            request_rel="",
        )
        self._ideas[idea_id] = idea_view
        return idea_view

    def get(self, idea_id: str) -> IdeaView:
        """One conversation."""
        if idea_id not in self._ideas:
            raise NotFoundError(f"idea {idea_id} not found")
        return self._ideas[idea_id]

    def answer(self, idea_id: str, text: str) -> IdeaView:
        """Add an answer; ask again or frame."""
        idea = self.get(idea_id)
        if idea.state != "asking":
            raise ConflictError(f"idea {idea_id} is not asking")
        owner_turn = IdeaTurnView(role="owner", text=text)
        new_turns = [*idea.turns, owner_turn]
        if wants_frame(text):
            return self._framed(idea, new_turns)
        planner_count = sum(1 for t in new_turns if t.role == "planner")
        if planner_count >= 3:
            return self._framed(idea, new_turns)
        questions_text = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(MOCK_QUESTIONS))
        planner_turn = IdeaTurnView(role="planner", text=questions_text)
        updated_turns = [*new_turns, planner_turn]
        updated_view = idea.model_copy(
            update={
                "turns": updated_turns,
                "rounds_left": rounds_left([_to_idea_turn(t) for t in updated_turns]),
            }
        )
        self._ideas[idea_id] = updated_view
        return updated_view

    def frame(self, idea_id: str) -> IdeaView:
        """Frame with the canned body."""
        idea = self.get(idea_id)
        if idea.state == "confirmed":
            raise ConflictError(f"idea {idea_id} is already confirmed")
        framed_view = idea.model_copy(
            update={
                "state": "framed",
                "framed": MOCK_FRAMED,
                "note_rel": f"drafts/{idea_id}.md",
            }
        )
        self._ideas[idea_id] = framed_view
        return framed_view

    def confirm(self, idea_id: str) -> IdeaView:
        """Mark confirmed with a made-up request path."""
        idea = self.get(idea_id)
        if idea.state != "framed":
            raise ConflictError(f"idea {idea_id} is not framed")
        confirmed_view = idea.model_copy(
            update={
                "state": "confirmed",
                "request_rel": f"requests/{idea_id}.md",
            }
        )
        self._ideas[idea_id] = confirmed_view
        return confirmed_view

    def check(self, idea_id: str) -> IdeaView:
        """Attach the canned web check; a later change marks it as being about an earlier plan."""
        idea = self.get(idea_id)
        if idea.state != "framed":
            raise ConflictError(f"idea {idea_id} is not framed")
        self._ideas[idea_id] = idea.model_copy(update={"check": MOCK_CHECK})
        return self._ideas[idea_id]
