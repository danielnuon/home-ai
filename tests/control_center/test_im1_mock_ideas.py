"""Tests for MockIdeas implementation (im1-mock-ideas)."""

import pytest

from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.mock.ideas import MOCK_FRAMED, MockIdeas


class TestStart:
    """start() returns the expected IdeaView."""

    def test_first_start(self) -> None:
        """First start gives idea-mock-1 with correct state and turns."""
        ideas = MockIdeas()
        view = ideas.start("x")
        assert view.id == "idea-mock-1"
        assert view.state == "asking"
        assert view.idea == "x"
        assert len(view.turns) == 1
        assert view.turns[0].role == "planner"
        assert (
            view.turns[0].text
            == "1. Who is it for?\n2. What does done look like?\n3. What must it never do?"
        )
        assert view.rounds_left == 2
        assert view.framed == ""
        assert view.note_rel == ""
        assert view.request_rel == ""

    def test_second_start(self) -> None:
        """Second start gives idea-mock-2."""
        ideas = MockIdeas()
        ideas.start("x")
        view = ideas.start("y")
        assert view.id == "idea-mock-2"
        assert view.state == "asking"

    def test_start_preserves_idea_text(self) -> None:
        """Start stores the idea text."""
        ideas = MockIdeas()
        view = ideas.start("my idea text")
        assert view.idea == "my idea text"


class TestGet:
    """get() returns the stored idea or raises NotFoundError."""

    def test_get_existing(self) -> None:
        """Get returns what start returned."""
        ideas = MockIdeas()
        expected = ideas.start("x")
        actual = ideas.get("idea-mock-1")
        assert actual.id == expected.id
        assert actual.state == expected.state
        assert actual.turns == expected.turns
        assert actual.rounds_left == expected.rounds_left

    def test_get_nonexistent(self) -> None:
        """get("nope") raises NotFoundError."""
        ideas = MockIdeas()
        with pytest.raises(NotFoundError):
            ideas.get("nope")


class TestAnswer:
    """answer() adds turns and may frame."""

    def test_answer_adds_owner_and_planner(self) -> None:
        """First answer adds owner turn and planner turn, rounds_left 1."""
        ideas = MockIdeas()
        ideas.start("x")
        view = ideas.answer("idea-mock-1", "my answer")
        assert view.state == "asking"
        assert len(view.turns) == 3  # 1 planner + 1 owner + 1 planner
        assert view.turns[0].role == "planner"
        assert view.turns[1].role == "owner"
        assert view.turns[1].text == "my answer"
        assert view.turns[2].role == "planner"
        assert view.rounds_left == 1

    def test_answer_frames_on_frame_it(self) -> None:
        """answer("Frame it!") frames at once."""
        ideas = MockIdeas()
        ideas.start("x")
        view = ideas.answer("idea-mock-1", "Frame it!")
        assert view.state == "framed"
        assert view.framed == MOCK_FRAMED
        assert view.note_rel == "drafts/idea-mock-1.md"

    def test_answer_frames_after_three_planner_turns(self) -> None:
        """After the third planner turn the next answer frames."""
        ideas = MockIdeas()
        ideas.start("x")
        # First answer: adds owner + planner (2 planners total)
        ideas.answer("idea-mock-1", "answer 1")
        # Second answer: adds owner + planner (3 planners total)
        ideas.answer("idea-mock-1", "answer 2")
        # Third answer: 3 planners already, so frames
        view = ideas.answer("idea-mock-1", "answer 3")
        assert view.state == "framed"
        assert view.framed == MOCK_FRAMED

    def test_answer_framed_raises_conflict(self) -> None:
        """Answering a framed idea raises ConflictError."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.answer("idea-mock-1", "Frame it!")
        with pytest.raises(ConflictError):
            ideas.answer("idea-mock-1", "another answer")


class TestFrame:
    """frame() sets state to framed."""

    def test_frame_sets_state(self) -> None:
        """Frame gives state framed with MOCK_FRAMED and note_rel."""
        ideas = MockIdeas()
        ideas.start("x")
        view = ideas.frame("idea-mock-1")
        assert view.state == "framed"
        assert view.framed == MOCK_FRAMED
        assert view.note_rel == "drafts/idea-mock-1.md"

    def test_frame_confirmed_raises_conflict(self) -> None:
        """Framing a confirmed idea raises ConflictError."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        ideas.confirm("idea-mock-1")
        with pytest.raises(ConflictError):
            ideas.frame("idea-mock-1")


class TestConfirm:
    """confirm() sets state to confirmed."""

    def test_confirm_sets_state(self) -> None:
        """Frame then confirm gives state confirmed and request_rel."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        view = ideas.confirm("idea-mock-1")
        assert view.state == "confirmed"
        assert view.request_rel == "requests/idea-mock-1.md"

    def test_confirm_again_raises_conflict(self) -> None:
        """Confirming again raises ConflictError."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        ideas.confirm("idea-mock-1")
        with pytest.raises(ConflictError):
            ideas.confirm("idea-mock-1")

    def test_confirm_asking_raises_conflict(self) -> None:
        """Confirming an asking idea raises ConflictError."""
        ideas = MockIdeas()
        ideas.start("x")
        with pytest.raises(ConflictError):
            ideas.confirm("idea-mock-1")


class TestAnswerTurnsInFramed:
    """answer() includes the owner turn when framing."""

    def test_answer_frame_it_includes_owner_turn(self) -> None:
        """After 'Frame it!' the owner turn is in the framed view's turns."""
        ideas = MockIdeas()
        ideas.start("x")
        view = ideas.answer("idea-mock-1", "Frame it!")
        assert view.state == "framed"
        # Owner turn should be present
        owner_turns = [t for t in view.turns if t.role == "owner"]
        assert len(owner_turns) == 1
        assert owner_turns[0].text == "Frame it!"

    def test_answer_three_planner_turns_includes_owner_turn(self) -> None:
        """After 3 planner turns the next answer includes the owner turn."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.answer("idea-mock-1", "answer 1")
        ideas.answer("idea-mock-1", "answer 2")
        view = ideas.answer("idea-mock-1", "answer 3")
        assert view.state == "framed"
        # Each answer adds an owner turn, so 3 owner turns total
        owner_turns = [t for t in view.turns if t.role == "owner"]
        assert len(owner_turns) == 3
        assert owner_turns[0].text == "answer 1"
        assert owner_turns[1].text == "answer 2"
        assert owner_turns[2].text == "answer 3"


class TestFrameTwice:
    """frame() on an already-framed idea should work (only confirmed blocks)."""

    def test_frame_twice_gives_framed_again(self) -> None:
        """Framing a framed idea gives state 'framed' again."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        view = ideas.frame("idea-mock-1")
        assert view.state == "framed"
        assert view.framed == MOCK_FRAMED
