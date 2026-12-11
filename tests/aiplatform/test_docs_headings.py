"""Tests for the headings function in docs_checks."""

from aiplatform.development.docs_checks import headings


class TestHeadingsPlain:
    """Test plain level-2 headings are found in order."""

    def test_single_heading(self) -> None:
        """A single level-2 heading is returned."""
        assert headings("## Hello") == ["Hello"]

    def test_multiple_headings(self) -> None:
        """Multiple level-2 headings are returned in order."""
        body = "## First\n## Second\n## Third"
        assert headings(body) == ["First", "Second", "Third"]

    def test_heading_with_trailing_spaces(self) -> None:
        """Trailing spaces on a heading line are stripped."""
        assert headings("## Hello   ") == ["Hello"]


class TestHeadingsIgnored:
    """Test that ###, #, and ##NoSpace are ignored."""

    def test_hash_three_ignored(self) -> None:
        """Level-3 headings are not returned."""
        assert headings("### Not a level-2 heading") == []

    def test_hash_one_ignored(self) -> None:
        """Level-1 headings are not returned."""
        assert headings("# Not a level-2 heading") == []

    def test_no_space_after_double_hash(self) -> None:
        """##NoSpace is not a heading."""
        assert headings("##NoSpace") == []


class TestHeadingsFenced:
    """Test that headings inside fenced blocks are ignored."""

    def test_backtick_fence(self) -> None:
        """Headings inside backtick fences are ignored."""
        body = "## Before\n```\n## Inside\n```\n## After"
        assert headings(body) == ["Before", "After"]

    def test_tilde_fence(self) -> None:
        """Headings inside tilde fences are ignored."""
        body = "## Before\n~~~\n## Inside\n~~~\n## After"
        assert headings(body) == ["Before", "After"]

    def test_unclosed_fence_hides_everything(self) -> None:
        """An unclosed fence hides all subsequent headings."""
        body = "## Before\n```\n## After"
        assert headings(body) == ["Before"]

    def test_empty_body(self) -> None:
        """An empty body returns an empty list."""
        assert headings("") == []
