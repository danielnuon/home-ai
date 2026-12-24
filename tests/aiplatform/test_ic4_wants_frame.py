"""Tests for wants_frame and rounds_left in idea_chat."""

from aiplatform.jobs.idea_chat import IdeaTurn, rounds_left, wants_frame


class TestWantsFrame:
    """Tests for the wants_frame function."""

    def test_frame_it(self) -> None:
        """'frame it' returns True."""
        assert wants_frame("frame it") is True

    def test_frame_it_capitalized(self) -> None:
        """'Frame it' returns True."""
        assert wants_frame("Frame it") is True

    def test_frame_it_uppercase_with_spaces(self) -> None:
        """'  FRAME   it ' returns True."""
        assert wants_frame("  FRAME   it ") is True

    def test_frame_it_with_dot(self) -> None:
        """'frame it.' returns True."""
        assert wants_frame("frame it.") is True

    def test_frame_it_with_exclamation(self) -> None:
        """'frame it!' returns True."""
        assert wants_frame("frame it!") is True

    def test_frame_it_with_tab(self) -> None:
        r"""'frame\tit' returns True."""
        assert wants_frame("frame\tit") is True

    def test_frame_only(self) -> None:
        """'frame' returns False."""
        assert wants_frame("frame") is False

    def test_frame_it_now(self) -> None:
        """'frame it now' returns False."""
        assert wants_frame("frame it now") is False

    def test_dont_frame_it(self) -> None:
        r"""'don't frame it' returns False."""
        assert wants_frame("don't frame it") is False

    def test_empty_string(self) -> None:
        """'' returns False."""
        assert wants_frame("") is False

    def test_framed_it(self) -> None:
        """'framed it' returns False."""
        assert wants_frame("framed it") is False


class TestRoundsLeft:
    """Tests for the rounds_left function."""

    def test_empty_turns(self) -> None:
        """rounds_left([]) == 3."""
        assert rounds_left([]) == 3

    def test_one_planner_turn(self) -> None:
        """With 1 planner turn rounds_left == 2."""
        turns = [IdeaTurn(role="planner", text="Q1?")]
        assert rounds_left(turns) == 2

    def test_two_owner_and_one_planner(self) -> None:
        """With 2 owner turns and 1 planner turn rounds_left == 2."""
        turns = [
            IdeaTurn(role="owner", text="My idea"),
            IdeaTurn(role="planner", text="Q1?"),
            IdeaTurn(role="owner", text="Answer"),
            IdeaTurn(role="owner", text="Answer2"),
        ]
        assert rounds_left(turns) == 2

    def test_four_planner_turns(self) -> None:
        """With 4 planner turns rounds_left == 0."""
        turns = [
            IdeaTurn(role="planner", text="Q1?"),
            IdeaTurn(role="planner", text="Q2?"),
            IdeaTurn(role="planner", text="Q3?"),
            IdeaTurn(role="planner", text="Q4?"),
        ]
        assert rounds_left(turns) == 0

    def test_rounds_never_negative(self) -> None:
        """rounds_left never returns a negative value."""
        turns = [IdeaTurn(role="planner", text="Q1?")] * 10
        assert rounds_left(turns) == 0
