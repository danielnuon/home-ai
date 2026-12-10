"""Tests for the headings function in docs_checks."""

from aiplatform.development.docs_checks import headings


class TestHeadingsBasic:
    """Tests for basic heading extraction."""

    def test_plain_headings_in_order(self):
        """Extract level-2 headings in order from plain text."""
        body = "## First\n## Second\n## Third"
        assert headings(body) == ["First", "Second", "Third"]

    def test_hash_and_triple_hash_ignored(self):
        """Level-1 and level-3 headings are ignored."""
        body = "# Title\n## Level2\n### Level3\n## Another"
        assert headings(body) == ["Level2", "Another"]

    def test_headings_inside_fenced_block_ignored(self):
        """Headings inside a fenced code block are ignored."""
        body = "## Real\n```\n## Fake\n```\n## AlsoReal"
        assert headings(body) == ["Real", "AlsoReal"]

    def test_text_after_heading_is_stripped(self):
        """Extra whitespace after heading text is stripped."""
        body = "##  Hello World  "
        assert headings(body) == ["Hello World"]

    def test_double_hash_no_space_is_not_a_heading(self):
        """##NoSpace is not a valid heading."""
        body = "##NoSpace\n## HasSpace"
        assert headings(body) == ["HasSpace"]

    def test_unclosed_fence_hides_everything_after(self):
        """An unclosed fence hides all subsequent headings."""
        body = "```\n## Hidden\n## AlsoHidden"
        assert headings(body) == []


class TestHeadingsEdgeCases:
    """Edge case tests for headings function."""

    def test_tilde_fences(self):
        """Tilde fences toggle in-code mode just like backtick fences."""
        body = "~~~\n## NotAHeading\n~~~\n## RealHeading"
        assert headings(body) == ["RealHeading"]

    def test_heading_with_trailing_spaces(self):
        """A heading line with trailing spaces is handled correctly."""
        body = "## Heading   "
        assert headings(body) == ["Heading"]

    def test_empty_body_gives_empty_list(self):
        """An empty body returns an empty list."""
        assert headings("") == []
