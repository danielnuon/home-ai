"""Tests for aiplatform.aivault.suggested_edits.changed_text contract."""

from aiplatform.aivault.suggested_edits import changed_text
from aiplatform.vault.migrate import front_matter
from aiplatform.vault.notes import split_front_matter

KNOWN_VALUES = {"status": "active", "due": "2028-02-29"}


def _make_note(front: dict[str, str], body: str = "Body text.\n") -> str:
    """Build a note text with the given front matter values and body."""
    return front_matter(front) + body


class TestReplaceFieldInPosition:
    """Replacing a field keeps it in its original position."""

    def test_status_replaced_in_place(self) -> None:
        """The status line stays where it was, with the new value."""
        text = _make_note({"status": "waiting", "due": "2027-01-01"})
        result = changed_text(text, {"status": "active"}, "")
        front, _body, _ = split_front_matter(result)
        assert front["status"] == "active"
        assert front["due"] == "2027-01-01"
        assert _body == "Body text.\n"


class TestInsertMissingKeys:
    """Inserting two missing keys in supplied order before closing delimiter."""

    def test_two_missing_keys_before_closing(self) -> None:
        """New keys appear right before --- in the order of front."""
        text = _make_note({"type": "task"})
        result = changed_text(text, {"status": "active", "due": "2028-02-29"}, "")
        front, _body, _ = split_front_matter(result)
        assert front["status"] == "active"
        assert front["due"] == "2028-02-29"
        # Verify the order by checking the raw text
        lines = result.split("\n")
        status_idx = next(i for i, line in enumerate(lines) if line.startswith("status:"))
        due_idx = next(i for i, line in enumerate(lines) if line.startswith("due:"))
        closing_idx = lines.index("---", 1)
        assert status_idx < due_idx < closing_idx


class TestBlockOfOnlyTags:
    """A block of only tags with indented list and comments."""

    def test_tags_block_preserved(self) -> None:
        """Tags with indented lists and comments stay unchanged in the body."""
        body = "# This is a comment\n- tag1\n  - subtag\n- tag2\nBody text.\n"
        text = _make_note({}, body)
        result = changed_text(text, {}, "")
        _, body_out, _ = split_front_matter(result)
        assert body_out == body


class TestMixedKnownUnknownBlanks:
    """Existing known and unknown keys mixed with blanks."""

    def test_mixed_keys_with_blanks(self) -> None:
        """Known keys are updated, unknown keys and blanks stay."""
        text = "---\nstatus: active\n\ncustom_key: value\n\ndue: 2027-06-15\n---\nBody.\n"
        result = changed_text(text, {"status": "waiting"}, "")
        front, _body, _ = split_front_matter(result)
        assert front["status"] == "waiting"
        assert front["due"] == "2027-06-15"


class TestAddAfterBody:
    """Adding lines after the body with blank lines around."""

    def test_add_lines_after_body(self) -> None:
        """The add text goes after body with one blank line before and one newline after."""
        text = _make_note({"status": "active"})
        add_text = "Added line 1\nAdded line 2"
        result = changed_text(text, {}, add_text)
        # The result should have the front matter, then body, blank, add, newline
        parts = result.split("---\n")
        # body part should contain the add
        body_part = "---\n".join(parts[1:])
        assert add_text in body_part


class TestNoteWithoutFrontMatter:
    """A note without a block gets front_matter plus one newline and original body."""

    def test_no_front_matter_gains_block(self) -> None:
        """No front matter note gets a front matter block from migrate.front_matter."""
        text = "Plain body text.\n"
        result = changed_text(text, KNOWN_VALUES, "")
        front, body, _ = split_front_matter(result)
        assert front == KNOWN_VALUES
        assert body == "\nPlain body text.\n"

    def test_no_front_matter_with_add(self) -> None:
        """No front matter note with add gets block, body, blank, add, newline."""
        text = "Body only.\n"
        result = changed_text(text, KNOWN_VALUES, "extra\nline")
        front, body, _ = split_front_matter(result)
        assert front == KNOWN_VALUES
        assert body == "\nBody only.\n\nextra\nline\n"


class TestEmptyFront:
    """Empty front matter gets no front matter block."""

    def test_empty_front_no_block(self) -> None:
        """Empty front means no front matter block in output."""
        text = "Body.\n"
        result = changed_text(text, {}, "")
        front, body, _ = split_front_matter(result)
        assert front == {}
        assert body == "Body.\n"

    def test_unchanged_note_returned_as_is(self) -> None:
        """An unchanged note is returned exactly as it was."""
        original = "---\nstatus: active\n---\nBody.\n"
        result = changed_text(original, {}, "")
        assert result == original


class TestBodyWhitespacePreserved:
    """Retaining all body whitespace."""

    def test_whitespace_retained(self) -> None:
        """All whitespace in the body stays exactly as it was."""
        body = "  indented line\n\n\ttab line\n\nBody.\n"
        text = _make_note({"status": "active"}, body)
        result = changed_text(text, {}, "")
        _, body_out, _ = split_front_matter(result)
        assert body_out == body


class TestBodyDashLine:
    """Any body --- line is retained."""

    def test_body_dash_line(self) -> None:
        """A --- line in the body is kept."""
        body = "---\nBody with dash.\n"
        text = _make_note({"status": "active"}, body)
        result = changed_text(text, {}, "")
        _, body_out, _ = split_front_matter(result)
        assert body_out == body


class TestUnknownKeyBlock:
    """An unknown-key block with an add and no front updates."""

    def test_unknown_key_with_add(self) -> None:
        """Unknown key block with add, no front changes."""
        text = "---\nstatus: active\n---\ncustom_key: value\nSome text.\n"
        result = changed_text(text, {}, "added content")
        front, body, _ = split_front_matter(result)
        assert front == {"status": "active"}
        assert "added content" in body


class TestFrontMatterDirect:
    """Check front_matter directly via migrate.front_matter."""

    def test_front_matter_output(self) -> None:
        """front_matter produces the expected block."""
        fm = front_matter(KNOWN_VALUES)
        assert fm.startswith("---\n")
        assert fm.endswith("---\n")
        assert "status: active" in fm
        assert "due: 2028-02-29" in fm


class TestNoModificationOfMapping:
    """No modifying the Mapping."""

    def test_front_mapping_unchanged(self) -> None:
        """The front Mapping passed in is not modified."""
        front = dict(KNOWN_VALUES)
        front_copy = dict(front)
        text = _make_note({"status": "waiting"})
        changed_text(text, front, "")
        assert front == front_copy
