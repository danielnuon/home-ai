"""Tests for changed_text refusing invalid regenerated notes."""

import pytest

from aiplatform.aivault.suggested_edits import EditError, changed_text

# A synthetic Markdown note with front matter and a body.
_NOTE = "---\ntype: note\nstatus: active\narea: test\ndue: 2026-01-01\n---\nSome task body.\n"

# A note with a comment in front matter and an unknown list key.
_NOTE_WITH_COMMENT = (
    "---\n"
    "type: note\n"
    "# A comment line\n"
    "status: active\n"
    "area: test\n"
    "---\n"
    "- unknown key: item1\n"
    "- unknown key: item2\n"
    "Some task body.\n"
)


class TestChangedTextInvalidDue:
    """Tests for an impossible due date."""

    def test_due_with_bad_date_raises(self) -> None:
        """A non-date due value raises EditError."""
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(_NOTE, {"due": "not-a-date"}, "")

    def test_due_with_impossible_date_raises(self) -> None:
        """A due date that is not a valid date raises EditError."""
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(_NOTE, {"due": "2026-02-30"}, "")


class TestChangedTextInvalidStatus:
    """Tests for an unknown status value."""

    def test_status_not_known_raises(self) -> None:
        """A status that is not in STATUSES raises EditError."""
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(_NOTE, {"status": "unknown_status"}, "")


class TestChangedTextUnknownFrontKey:
    """Tests for an unknown front matter key."""

    def test_unknown_key_in_front_raises(self) -> None:
        """A front key not in FIELDS raises EditError."""
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(_NOTE, {"nonexistent_key": "value"}, "")


class TestChangedTextLoneSurrogate:
    """Tests for a lone surrogate in the note text."""

    def test_lone_surrogate_raises(self) -> None:
        """A note containing a lone surrogate character raises EditError."""
        note_with_surrogate = _NOTE.replace("body", "bod\udc00y")
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(note_with_surrogate, {}, "")


class TestChangedTextRepeatedKnownKey:
    """Tests for a repeated known front matter key."""

    def test_repeated_known_key_raises(self) -> None:
        """A note with a repeated known key raises EditError."""
        note_with_repeat = (
            "---\ntype: note\nstatus: active\narea: test\narea: other\n---\nSome task body.\n"
        )
        with pytest.raises(EditError, match=r"That note can't be changed here\."):
            changed_text(note_with_repeat, {}, "")


class TestChangedTextValidLeapDay:
    """Tests for a valid edit with leap day and unknown list keys."""

    def test_valid_leap_day_due_preserves_comment_and_unknown_list(self) -> None:
        """Setting due to a leap day and status to waiting preserves comments and unknown list keys."""
        note = _NOTE_WITH_COMMENT
        result = changed_text(note, {"due": "2028-02-29", "status": "waiting"}, "")
        assert "2028-02-29" in result
        assert "status: waiting" in result
        assert "# A comment line" in result
        assert "- unknown key: item1" in result
        assert "- unknown key: item2" in result
        assert "Some task body." in result


class TestChangedTextTrailingLineBreaks:
    """Tests for preserving trailing line breaks on add-only edits."""

    def test_add_only_preserves_three_trailing_line_breaks(self) -> None:
        """An add-only edit keeps existing text intact when there are three trailing line breaks."""
        note = "---\ntype: note\nstatus: active\n---\nSome task body.\n\n\n"
        result = changed_text(note, {}, "Added line")
        assert "Added line" in result
        # The original body with three trailing line breaks should be preserved.
        assert "Some task body.\n\n\n" in result
        assert result == note + "Added line\n"
