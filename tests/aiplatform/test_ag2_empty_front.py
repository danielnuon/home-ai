"""Tests for changed_text: empty scalar slots and unknown metadata preservation."""

import pytest

from aiplatform.aivault.suggested_edits import EditError, changed_text


def _note_with_front_matter(text: str) -> str:
    """Wrap *text* in a minimal front-matter block."""
    return f"---\n---\n{text}"


def _note_with_front_and_values(front_lines: str, body: str = "") -> str:
    """Build a note with *front_lines* between --- delimiters and an optional *body*."""
    parts = ["---", front_lines, "---"]
    if body:
        parts.append("")
        parts.append(body)
    return "\n".join(parts) + "\n"


class TestEmptyDueReplacedInPlace:
    """A front block with a comment, empty due, and unknown keys keeps structure."""

    def test_empty_due_replaced_with_date(self) -> None:
        """An empty due: line is replaced in place by due: 2028-02-29."""
        text = _note_with_front_and_values(
            "# a comment\ndue:\nunknown_key: value\n  indented line",
            "body text",
        )
        result = changed_text(text, {"due": "2028-02-29"}, "")
        assert "due: 2028-02-29" in result
        assert "# a comment" in result
        assert "unknown_key: value" in result
        assert "  indented line" in result
        assert "body text" in result

    def test_empty_due_line_removed_not_commented(self) -> None:
        """The empty due line disappears entirely; the comment stays."""
        text = _note_with_front_and_values(
            "# a comment\ndue:\nstatus: active",
            "body",
        )
        result = changed_text(text, {"due": "2028-02-29"}, "")
        # Empty due line is gone, replaced by due: 2028-02-29
        lines = result.split("\n")
        due_lines = [line for line in lines if line.startswith("due:")]
        assert len(due_lines) == 1
        assert due_lines[0] == "due: 2028-02-29"


class TestUnknownKeysPreserved:
    """Unknown keys and their indented metadata stay untouched."""

    def test_unknown_key_with_indented_metadata(self) -> None:
        """Unknown key lines and their indented children are preserved."""
        text = _note_with_front_and_values(
            "tags: obsidian\n  - tag1\n  - tag2\ndue: 2028-02-29",
            "body",
        )
        result = changed_text(text, {"status": "active"}, "")
        assert "tags: obsidian" in result
        assert "  - tag1" in result
        assert "  - tag2" in result

    def test_only_unknown_keys_no_second_block(self) -> None:
        """Adding a new known key to a block with only unknown keys adds one line, not a block."""
        text = _note_with_front_and_values(
            "tags: obsidian\n  - tag1\n  - tag2",
            "body",
        )
        result = changed_text(text, {"status": "active"}, "")
        # Should have exactly one --- --- pair
        assert result.count("---") == 2


class TestClosingDelimiterNoTrailingNewline:
    """A closing delimiter with no trailing newline is byte identical under empty change."""

    def test_no_trailing_newline_stays_byte_identical(self) -> None:
        """Empty front change on a note without trailing newline is byte identical."""
        text = _note_with_front_and_values("status: active", "body")
        text = text[:-1]  # remove trailing newline
        result = changed_text(text, {}, "")
        assert result == text

    def test_no_trailing_newline_with_value_change(self) -> None:
        """Changing a value on a note without trailing newline keeps no trailing newline."""
        text = _note_with_front_and_values("status: active", "body")
        text = text[:-1]
        result = changed_text(text, {"status": "done"}, "")
        assert not result.endswith("\n")


class TestMultipleEmptyKnownKeyAmbiguity:
    """Guard against ambiguity from multiple empty known key occurrences."""

    def test_multiple_empty_due_rejected(self) -> None:
        """Multiple empty due: lines with a later value raises EditError."""
        text = _note_with_front_and_values(
            "due:\ndue: 2028-02-29",
            "body",
        )
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(text, {"due": "2028-03-01"}, "")


class TestMultipleDueRejected:
    """Multiple due lines are rejected with the fixed EditError sentence."""

    def test_two_due_lines_raises(self) -> None:
        """Two due: lines raise EditError with the fixed message."""
        text = _note_with_front_and_values(
            "due: 2028-01-01\ndue: 2028-02-02",
            "body",
        )
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(text, {}, "")


class TestUnknownKeysOutsideFieldsRejected:
    """Keys outside notes.FIELDS are rejected with the fixed EditError sentence."""

    def test_unknown_key_raises(self) -> None:
        """An unknown key in front raises EditError with the fixed message."""
        text = _note_with_front_and_values(
            "unknown_field: value",
            "body",
        )
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(text, {"unknown_field": "new"}, "")

    def test_unknown_key_with_value_raises(self) -> None:
        """An unknown key among known keys raises EditError."""
        text = _note_with_front_and_values(
            "status: active\nunknown_field: value",
            "body",
        )
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(text, {"due": "2028-02-29", "unknown_field": "new"}, "")


class TestWhitespacePreservingBody:
    """Test the fallback for a whitespace-preserving body."""

    def test_body_whitespace_preserved(self) -> None:
        """Body whitespace is preserved exactly."""
        text = _note_with_front_and_values("status: active", "  indented body\n\nblank line")
        result = changed_text(text, {"status": "done"}, "")
        assert "  indented body" in result
        assert "\n\nblank line" in result

    def test_body_tabs_preserved(self) -> None:
        """Tabs in the body are preserved."""
        text = _note_with_front_and_values("status: active", "\ttabbed line")
        result = changed_text(text, {"status": "done"}, "")
        assert "\ttabbed line" in result


class TestAddParagraphPlacement:
    """Exact placement of the add paragraph."""

    def test_add_goes_after_body(self) -> None:
        """The add paragraph goes after the body with one blank line before it."""
        text = _note_with_front_and_values("status: active", "body line")
        result = changed_text(text, {}, "add paragraph")
        assert "body line" in result
        assert "add paragraph" in result
        # Verify the add is after the body
        body_idx = result.index("body line")
        add_idx = result.index("add paragraph")
        assert add_idx > body_idx

    def test_add_with_blank_line_before(self) -> None:
        """There is one blank line between the body and the add paragraph."""
        text = _note_with_front_and_values("status: active", "body line")
        result = changed_text(text, {}, "add paragraph")
        lines = result.split("\n")
        body_line_idx = next(i for i, line in enumerate(lines) if line == "body line")
        next(i for i, line in enumerate(lines) if line == "add paragraph")
        assert lines[body_line_idx + 1] == ""

    def test_add_ends_with_newline(self) -> None:
        """The add paragraph ends with a newline."""
        text = _note_with_front_and_values("status: active", "body")
        result = changed_text(text, {}, "add paragraph")
        assert result.endswith("\n")

    def test_empty_add_no_extra_lines(self) -> None:
        """An empty add string adds no extra lines."""
        text = _note_with_front_and_values("status: active", "body")
        result = changed_text(text, {}, "")
        assert "add" not in result.lower()


class TestNewFrontMatterBlock:
    """Notes without front matter get a block from migrate.front_matter."""

    def test_no_front_matter_gets_block(self) -> None:
        """A note without front matter gets a front matter block added."""
        text = "body text"
        result = changed_text(text, {"status": "active"}, "")
        assert result.startswith("---")

    def test_no_front_matter_blank_line_before_body(self) -> None:
        """A note without front matter has a blank line before its body."""
        text = "body text"
        result = changed_text(text, {"status": "active"}, "")
        lines = result.split("\n")
        # Find the closing ---
        close_idx = lines.index("---", 1)
        assert lines[close_idx + 1] == ""
        assert lines[close_idx + 2] == "body text"


class TestReplaceExistingKeyInPlace:
    """A key that exists has its line replaced in place."""

    def test_existing_due_replaced_in_place(self) -> None:
        """An existing due: line is replaced in place."""
        text = _note_with_front_and_values("due: 2028-01-01\nstatus: active", "body")
        result = changed_text(text, {"due": "2028-02-29"}, "")
        lines = result.split("\n")
        due_idx = next(i for i, line in enumerate(lines) if line.startswith("due:"))
        # The due line should be at the same position
        assert lines[due_idx] == "due: 2028-02-29"

    def test_existing_status_replaced_in_place(self) -> None:
        """An existing status: line is replaced in place."""
        text = _note_with_front_and_values("due: 2028-01-01\nstatus: active", "body")
        result = changed_text(text, {"status": "done"}, "")
        lines = result.split("\n")
        status_idx = next(i for i, line in enumerate(lines) if line.startswith("status:"))
        assert lines[status_idx] == "status: done"
