"""Tests for split_frontmatter in docs_checks (spec 22.9, decision 235)."""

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
    """Basic parsing of the main document fixture."""

    def test_returns_tuple(self) -> None:
        """The main document returns a (frontmatter, body) tuple."""
        result = split_frontmatter(DOC)
        assert result is not None
        fm, body = result
        assert isinstance(fm, dict)
        assert isinstance(body, str)

    def test_title_preserves_colon(self) -> None:
        """Title keeps the colon inside the value."""
        fm, _ = split_frontmatter(DOC)
        assert fm["title"] == "Use MLX: fast local inference"

    def test_type_strips_comment(self) -> None:
        """Type value has the trailing comment removed."""
        fm, _ = split_frontmatter(DOC)
        assert fm["type"] == "adr"

    def test_covers_parsed_as_list(self) -> None:
        """Covers is parsed as a list of paths."""
        fm, _ = split_frontmatter(DOC)
        assert fm["covers"] == ["src/gateway/**", "docs/a.md"]

    def test_supersedes_empty_list(self) -> None:
        """An empty bracket pair becomes an empty list."""
        fm, _ = split_frontmatter(DOC)
        assert fm["supersedes"] == []

    def test_created_keeps_quotes(self) -> None:
        """Single-quoted values have quotes removed."""
        fm, _ = split_frontmatter(DOC)
        assert fm["created"] == "2026-10-24"

    def test_body_after_frontmatter(self) -> None:
        """Body starts after the closing ---."""
        _, body = split_frontmatter(DOC)
        assert body == "# Body\n---\n"


class TestEdgeCases:
    """Edge cases that must return None or behave specially."""

    def test_no_leading_dashes(self) -> None:
        """Document without leading --- returns None."""
        assert split_frontmatter("id: foo\n---\nbody") is None

    def test_unclosed_frontmatter(self) -> None:
        """Frontmatter without closing --- returns None."""
        assert split_frontmatter("---\nid: foo\n") is None

    def test_just_text_line(self) -> None:
        """A line with no colon in frontmatter returns None."""
        text = "---\njust text\n---\nbody"
        assert split_frontmatter(text) is None

    def test_uppercase_key(self) -> None:
        """A key with uppercase letters returns None."""
        text = "---\nKey: x\n---\nbody"
        assert split_frontmatter(text) is None

    def test_repeated_key(self) -> None:
        """A repeated key returns None."""
        text = "---\nid: foo\nid: bar\n---\nbody"
        assert split_frontmatter(text) is None

    def test_empty_document(self) -> None:
        """An empty document returns None."""
        assert split_frontmatter("") is None

    def test_list_with_extra_spaces(self) -> None:
        """[ a , , b ] becomes ['a', 'b'] with empty items removed."""
        text = "---\nitems: [ a , , b ]\n---\nbody"
        fm, _ = split_frontmatter(text)
        assert fm["items"] == ["a", "b"]

    def test_blank_lines_skipped(self) -> None:
        """Blank lines inside frontmatter are skipped."""
        text = "---\nid: foo\n\n---\nbody"
        fm, _ = split_frontmatter(text)
        assert fm["id"] == "foo"

    def test_comment_lines_skipped(self) -> None:
        """Comment lines inside frontmatter are skipped."""
        text = "---\n# a comment\nid: foo\n---\nbody"
        fm, _ = split_frontmatter(text)
        assert fm["id"] == "foo"

    def test_crlf_line_endings(self) -> None:
        r"""CRLF line endings parse the same as LF."""
        text = "---\r\nid: foo\r\ntype: adr\r\n---\r\nbody\r\n"
        fm, body = split_frontmatter(text)
        assert fm["id"] == "foo"
        assert fm["type"] == "adr"
        assert body == "body\n"
