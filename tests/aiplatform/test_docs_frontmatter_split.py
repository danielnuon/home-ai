"""Tests for split_frontmatter in docs_checks."""

from aiplatform.development.docs_checks import split_frontmatter

DOC = """---
id: ADR-0007
title: Use MLX: fast local inference
type: adr            # adr | prd
status: accepted
covers: [src/gateway/**, docs/a.md]
supersedes: []
created: '2026-10-24'
---
# Body
---
"""


class TestBasicParsing:
    """Basic parsing tests for split_frontmatter."""

    def test_main_fixture(self):
        """The main DOC fixture parses correctly."""
        result = split_frontmatter(DOC)
        assert result is not None
        fm, body = result
        assert fm["title"] == "Use MLX: fast local inference"
        assert fm["type"] == "adr"
        assert fm["covers"] == ["src/gateway/**", "docs/a.md"]
        assert fm["supersedes"] == []
        assert fm["created"] == "2026-10-24"
        assert body == "# Body\n---\n"

    def test_id_parsed(self):
        """The id field is parsed correctly."""
        result = split_frontmatter(DOC)
        assert result is not None
        fm, _ = result
        assert fm["id"] == "ADR-0007"

    def test_status_parsed(self):
        """The status field is parsed correctly."""
        result = split_frontmatter(DOC)
        assert result is not None
        fm, _ = result
        assert fm["status"] == "accepted"

    def test_trailing_comment_removed(self):
        """Trailing # comments are stripped from values."""
        result = split_frontmatter(DOC)
        assert result is not None
        fm, _ = result
        assert fm["type"] == "adr"

    def test_colon_in_value_preserved(self):
        """Colons inside values are preserved (split at first colon only)."""
        result = split_frontmatter(DOC)
        assert result is not None
        fm, _ = result
        assert fm["title"] == "Use MLX: fast local inference"


class TestEdgeCases:
    """Edge case tests for split_frontmatter."""

    def test_no_leading_dashes(self):
        """No leading --- returns None."""
        assert split_frontmatter("id: test") is None

    def test_unclosed_frontmatter(self):
        """Unclosed frontmatter (no closing ---) returns None."""
        text = "---\nid: test\n---\n"
        # This one is closed, so let's make it unclosed
        text = "---\nid: test\n"
        assert split_frontmatter(text) is None

    def test_just_text_line(self):
        """A line that is just text (no colon) returns None."""
        text = "---\njust text\n---\n"
        assert split_frontmatter(text) is None

    def test_uppercase_key(self):
        """An uppercase key returns None."""
        text = "---\nKey: x\n---\n"
        assert split_frontmatter(text) is None

    def test_repeated_key(self):
        """A repeated key returns None."""
        text = "---\nid: A\nid: B\n---\n"
        assert split_frontmatter(text) is None

    def test_empty_document(self):
        """An empty document returns None."""
        assert split_frontmatter("") is None

    def test_list_with_spaces_and_blanks(self):
        """[ a , , b ] parses to ['a', 'b']."""
        text = "---\nitems: [ a , , b ]\n---\n"
        result = split_frontmatter(text)
        assert result is not None
        fm, _ = result
        assert fm["items"] == ["a", "b"]

    def test_blank_lines_skipped(self):
        """Blank lines in frontmatter are skipped."""
        text = "---\nid: A\n\ntype: adr\n---\n"
        result = split_frontmatter(text)
        assert result is not None
        fm, _ = result
        assert fm["id"] == "A"
        assert fm["type"] == "adr"

    def test_comment_lines_skipped(self):
        """Comment lines in frontmatter are skipped."""
        text = "---\n# a comment\nid: A\n---\n"
        result = split_frontmatter(text)
        assert result is not None
        fm, _ = result
        assert fm["id"] == "A"

    def test_crlf_line_endings(self):
        r"""\\r\\n line endings parse the same as \\n."""
        text = "---\nid: A\r\ntype: adr\r\n---\r\n"
        result = split_frontmatter(text)
        assert result is not None
        fm, _ = result
        assert fm["id"] == "A"
        assert fm["type"] == "adr"

    def test_empty_frontmatter_block(self):
        """A frontmatter block with no keys returns an empty dict."""
        text = "---\n---\nbody\n"
        result = split_frontmatter(text)
        assert result is not None
        fm, body = result
        assert fm == {}
        assert body == "body\n"
