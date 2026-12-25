"""Tests for MockIdeas.revise (im2-mock-revise)."""

import pytest

from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.mock.ideas import MOCK_FRAMED, MockIdeas
from control_center.contract.ideas import IDEAS_SHOWN


class TestRevise:
    """revise() on a framed idea."""

    def test_revise_keeps_framed_state(self) -> None:
        """Revise of a framed idea keeps state 'framed'."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        view = ideas.revise("idea-mock-1", "new text")
        assert view.state == "framed"

    def test_revise_adds_two_turns_in_order(self) -> None:
        """Revise adds exactly a planner turn then an owner turn."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        view = ideas.revise("idea-mock-1", "new text")
        # Original: 1 planner turn from start
        # After frame: still 1 turn (frame doesn't add turns)
        # After revise: +1 planner (framed text) +1 owner (text) = 3 turns
        assert len(view.turns) == 3
        assert view.turns[1].role == "planner"
        assert view.turns[1].text == MOCK_FRAMED
        assert view.turns[2].role == "owner"
        assert view.turns[2].text == "new text"

    def test_revise_get_returns_same(self) -> None:
        """After revise, get returns the same view."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        view = ideas.revise("idea-mock-1", "new text")
        got = ideas.get("idea-mock-1")
        assert got.id == view.id
        assert got.state == view.state
        assert got.turns == view.turns
        assert got.rounds_left == view.rounds_left
        assert got.framed == view.framed

    def test_revise_asking_raises_conflict(self) -> None:
        """Revise of an asking idea raises ConflictError."""
        ideas = MockIdeas()
        ideas.start("x")
        with pytest.raises(ConflictError):
            ideas.revise("idea-mock-1", "new text")

    def test_revise_confirmed_raises_conflict(self) -> None:
        """Revise of a confirmed idea raises ConflictError."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        ideas.confirm("idea-mock-1")
        with pytest.raises(ConflictError):
            ideas.revise("idea-mock-1", "new text")

    def test_revise_blank_text_raises_conflict(self) -> None:
        """Revise with blank text raises ConflictError."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        with pytest.raises(ConflictError):
            ideas.revise("idea-mock-1", "   ")

    def test_revise_unknown_id_raises_not_found(self) -> None:
        """Revise of an unknown id raises NotFoundError."""
        ideas = MockIdeas()
        with pytest.raises(NotFoundError):
            ideas.revise("idea-mock-999", "new text")

    def test_revise_leaves_idea_unchanged_on_conflict(self) -> None:
        """Revise of a non-framed idea leaves the idea unchanged."""
        ideas = MockIdeas()
        ideas.start("x")
        original = ideas.get("idea-mock-1")
        with pytest.raises(ConflictError):
            ideas.revise("idea-mock-1", "new text")
        after = ideas.get("idea-mock-1")
        assert after.id == original.id
        assert after.state == original.state
        assert after.turns == original.turns

    def test_revise_then_confirm_works(self) -> None:
        """After revise, confirm still works."""
        ideas = MockIdeas()
        ideas.start("x")
        ideas.frame("idea-mock-1")
        ideas.revise("idea-mock-1", "new text")
        view = ideas.confirm("idea-mock-1")
        assert view.state == "confirmed"


class TestRecent:
    """recent() returns the newest ideas."""

    def test_recent_three_ideas_newest_first(self) -> None:
        """Three ideas come newest first with id, title and state."""
        ideas = MockIdeas()
        ideas.start("first")
        ideas.start("second")
        ideas.start("third")
        result = ideas.recent()
        assert len(result.ideas) == 3
        assert result.ideas[0].id == "idea-mock-3"
        assert result.ideas[0].title == "third"
        assert result.ideas[0].state == "asking"
        assert result.ideas[1].id == "idea-mock-2"
        assert result.ideas[1].title == "second"
        assert result.ideas[2].id == "idea-mock-1"
        assert result.ideas[2].title == "first"

    def test_recent_blank_lines_title(self) -> None:
        """An idea starting with blank lines gets its first line with text as title."""
        ideas = MockIdeas()
        ideas.start("\n\nhello world")
        result = ideas.recent()
        assert result.ideas[0].title == "hello world"

    def test_recent_title_at_most_80_chars(self) -> None:
        """Title is at most 80 characters."""
        ideas = MockIdeas()
        long_text = "a" * 200
        ideas.start(long_text)
        result = ideas.recent()
        assert len(result.ideas[0].title) <= 80

    def test_recent_exceeds_shown(self) -> None:
        """IDEAS_SHOWN + 1 ideas give IDEAS_SHOWN rows without the oldest."""
        ideas = MockIdeas()
        for i in range(IDEAS_SHOWN + 1):
            ideas.start(f"idea {i}")
        result = ideas.recent()
        assert len(result.ideas) == IDEAS_SHOWN
        # Oldest (idea-mock-1) should be excluded
        assert result.ideas[0].id == "idea-mock-51"
        assert result.ideas[-1].id == "idea-mock-2"
