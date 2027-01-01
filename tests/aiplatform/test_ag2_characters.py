"""Tests for check_values in aiplatform.aivault.suggested_edits.

Exercise the public check_values contract directly from aiplatform.aivault.suggested_edits
with only made-up in-memory inputs. No filesystem access, mocks or assertions about the
present stub. Use valid task creation and edit payloads as controls. Pin lengths
120/121 title, 200/201 next_action, 500/501 text and add. Check ordinary combined Unicode
is preserved. Require EditError with the exact fixed check_values sentence for embedded
zero width space, bidi overrides, isolate, BOM, NUL, CR, tab, Unicode line and paragraph
separators, a private-use character and a surrogate. Check LF accepted strictly for text
and add, 5 lines accepted, 6 refused, inner --- delimiter refused, and a line containing
x---y accepted. No echo of the input.
"""

from typing import ClassVar

import pytest

from aiplatform.aivault.suggested_edits import (
    EditError,
    check_values,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_VALID_NOTE_EDIT = {
    "status": "active",
    "due": "2026-12-25",
    "next_action": "review the report",
    "add": "new line",
}

_VALID_NOTE_CREATE = {
    "type": "note",
    "title": "My note",
    "area": "work",
}

_VALID_NOTE_FILE = {
    "type": "note",
    "area": "work",
}

_VALID_NOTE_DONE: dict[str, str] = {}

_AREAS = ["work", "home"]

# ---------------------------------------------------------------------------
# Control: valid payloads must be accepted
# ---------------------------------------------------------------------------


class TestValidPayloads:
    """Valid payloads are accepted and returned unchanged."""

    def test_valid_note_edit_passes(self) -> None:
        """A minimal valid note.edit payload is accepted."""
        result = check_values("note.edit", _VALID_NOTE_EDIT.copy(), _AREAS)
        assert result == _VALID_NOTE_EDIT

    def test_valid_note_create_passes(self) -> None:
        """A minimal valid note.create payload is accepted."""
        result = check_values("note.create", _VALID_NOTE_CREATE.copy(), _AREAS)
        assert result == _VALID_NOTE_CREATE

    def test_valid_note_file_passes(self) -> None:
        """A minimal valid note.file payload is accepted."""
        result = check_values("note.file", _VALID_NOTE_FILE.copy(), _AREAS)
        assert result == _VALID_NOTE_FILE

    def test_valid_note_done_passes(self) -> None:
        """An empty note.done payload is accepted."""
        result = check_values("note.done", _VALID_NOTE_DONE, _AREAS)
        assert result == _VALID_NOTE_DONE

    def test_combined_unicode_is_preserved(self) -> None:
        """Ordinary combined Unicode is preserved through check_values."""
        values: dict[str, str] = {
            "type": "note",
            "title": "Caf\u00e9 \u0301",  # combining accent
            "area": "work",
        }
        result = check_values("note.create", values, _AREAS)
        assert result["title"] == values["title"]

    def test_title_at_120_chars_passes(self) -> None:
        """A title of exactly 120 characters is accepted."""
        title = "a" * 120
        values: dict[str, str] = {
            "type": "note",
            "title": title,
            "area": "work",
        }
        result = check_values("note.create", values, _AREAS)
        assert result["title"] == title

    def test_title_at_121_chars_fails(self) -> None:
        """A title of 121 characters raises EditError."""
        title = "a" * 121
        values: dict[str, str] = {
            "type": "note",
            "title": title,
            "area": "work",
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.create", values, _AREAS)

    def test_next_action_at_200_chars_passes(self) -> None:
        """A next_action of exactly 200 characters is accepted."""
        action = "a" * 200
        values: dict[str, str] = {
            "status": "active",
            "next_action": action,
        }
        result = check_values("note.edit", values, _AREAS)
        assert result["next_action"] == action

    def test_next_action_at_201_chars_fails(self) -> None:
        """A next_action of 201 characters raises EditError."""
        action = "a" * 201
        values: dict[str, str] = {
            "status": "active",
            "next_action": action,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.edit", values, _AREAS)

    def test_text_at_500_chars_passes(self) -> None:
        """A text value of exactly 500 characters is accepted."""
        text = "a" * 500
        values: dict[str, str] = {
            **_VALID_NOTE_CREATE,
            "text": text,
        }
        result = check_values("note.create", values, _AREAS)
        assert result["text"] == text

    def test_text_at_501_chars_fails(self) -> None:
        """A text value of 501 characters raises EditError."""
        text = "a" * 501
        values: dict[str, str] = {
            **_VALID_NOTE_CREATE,
            "text": text,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.create", values, _AREAS)

    def test_add_at_500_chars_passes(self) -> None:
        """An add value of exactly 500 characters is accepted."""
        add_text = "a" * 500
        values: dict[str, str] = {
            "status": "active",
            "add": add_text,
        }
        result = check_values("note.edit", values, _AREAS)
        assert result["add"] == add_text

    def test_add_at_501_chars_fails(self) -> None:
        """An add value of 501 characters raises EditError."""
        add_text = "a" * 501
        values: dict[str, str] = {
            "status": "active",
            "add": add_text,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.edit", values, _AREAS)


# ---------------------------------------------------------------------------
# Forbidden characters: category C* or Zl or Zp
# ---------------------------------------------------------------------------


class TestForbiddenCharacters:
    """Characters in category C or Zl/Zp must raise EditError."""

    _BANNED_CHARS: ClassVar[list[tuple[str, str]]] = [
        ("zero width space", "\u200b"),
        ("bidi override", "\u202e"),
        ("isolate", "\u2066"),
        ("BOM", "\ufeff"),
        ("NUL", "\x00"),
        ("CR", "\r"),
        ("tab", "\t"),
        ("line separator", "\u2028"),
        ("paragraph separator", "\u2029"),
        ("private use", "\ue000"),
    ]

    def _surrogate_values(self) -> dict[str, str]:
        """Return a note.edit payload with a surrogate character."""
        return {
            "status": "active",
            "add": "safe" + "\ud800",
        }

    @pytest.mark.parametrize("name,char", _BANNED_CHARS)
    def test_forbidden_char_in_title(self, name: str, char: str) -> None:
        """A forbidden character in title raises EditError."""
        values: dict[str, str] = {
            "type": "note",
            "title": "safe" + char,
            "area": "work",
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.create", values, _AREAS)

    @pytest.mark.parametrize("name,char", _BANNED_CHARS)
    def test_forbidden_char_in_next_action(self, name: str, char: str) -> None:
        """A forbidden character in next_action raises EditError."""
        values: dict[str, str] = {
            "status": "active",
            "next_action": "safe" + char,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.edit", values, _AREAS)

    @pytest.mark.parametrize("name,char", _BANNED_CHARS)
    def test_forbidden_char_in_add(self, name: str, char: str) -> None:
        """A forbidden character in add raises EditError."""
        values: dict[str, str] = {
            "status": "active",
            "add": "safe" + char,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.edit", values, _AREAS)

    def test_surrogate_in_title(self) -> None:
        """A surrogate in title raises EditError."""
        values: dict[str, str] = {
            "type": "note",
            "title": "safe" + "\ud800",
            "area": "work",
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.create", values, _AREAS)

    def test_surrogate_in_add(self) -> None:
        """A surrogate in add raises EditError."""
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.edit", self._surrogate_values(), _AREAS)


# ---------------------------------------------------------------------------
# Line handling for text and add
# ---------------------------------------------------------------------------


class TestLineHandling:
    """LF is accepted strictly for text and add fields."""

    def test_text_with_5_lines_accepted(self) -> None:
        """text with 5 lines is accepted."""
        text = "line1\nline2\nline3\nline4\nline5"
        values: dict[str, str] = {
            **_VALID_NOTE_CREATE,
            "text": text,
        }
        result = check_values("note.create", values, _AREAS)
        assert result["text"] == text

    def test_text_with_6_lines_refused(self) -> None:
        """text with 6 lines raises EditError."""
        text = "line1\nline2\nline3\nline4\nline5\nline6"
        values: dict[str, str] = {
            **_VALID_NOTE_CREATE,
            "text": text,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.create", values, _AREAS)

    def test_add_with_5_lines_accepted(self) -> None:
        """add with 5 lines is accepted."""
        add_text = "line1\nline2\nline3\nline4\nline5"
        values: dict[str, str] = {
            "status": "active",
            "add": add_text,
        }
        result = check_values("note.edit", values, _AREAS)
        assert result["add"] == add_text

    def test_add_with_6_lines_refused(self) -> None:
        """add with 6 lines raises EditError."""
        add_text = "line1\nline2\nline3\nline4\nline5\nline6"
        values: dict[str, str] = {
            "status": "active",
            "add": add_text,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.edit", values, _AREAS)

    def test_inner_delimiter_refused(self) -> None:
        """A line that is exactly '---' in text raises EditError."""
        text = "line1\n---\nline3"
        values: dict[str, str] = {
            **_VALID_NOTE_CREATE,
            "text": text,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.create", values, _AREAS)

    def test_inner_delimiter_in_add_refused(self) -> None:
        """A line that is exactly '---' in add raises EditError."""
        add_text = "line1\n---\nline3"
        values: dict[str, str] = {
            "status": "active",
            "add": add_text,
        }
        with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
            check_values("note.edit", values, _AREAS)

    def test_line_containing_xdash_y_accepted(self) -> None:
        """A line containing x---y is accepted (not exactly '---')."""
        text = "line1\nx---y\nline3"
        values: dict[str, str] = {
            **_VALID_NOTE_CREATE,
            "text": text,
        }
        result = check_values("note.create", values, _AREAS)
        assert result["text"] == text

    def test_add_line_containing_xdash_y_accepted(self) -> None:
        """A line containing x---y in add is accepted."""
        add_text = "line1\nx---y\nline3"
        values: dict[str, str] = {
            "status": "active",
            "add": add_text,
        }
        result = check_values("note.edit", values, _AREAS)
        assert result["add"] == add_text


# ---------------------------------------------------------------------------
# No echo of the input
# ---------------------------------------------------------------------------


class TestNoEcho:
    """The function must not echo the input back in error messages."""

    def test_error_message_contains_no_input_text(self) -> None:
        """Error message for a too-long title must not contain the title."""
        title = "a" * 121
        values: dict[str, str] = {
            "type": "note",
            "title": title,
            "area": "work",
        }
        with pytest.raises(EditError) as exc_info:
            check_values("note.create", values, _AREAS)
        error_msg = str(exc_info.value)
        assert title not in error_msg

    def test_error_message_contains_no_input_next_action(self) -> None:
        """Error message for a too-long next_action must not contain it."""
        action = "b" * 201
        values: dict[str, str] = {
            "status": "active",
            "next_action": action,
        }
        with pytest.raises(EditError) as exc_info:
            check_values("note.edit", values, _AREAS)
        error_msg = str(exc_info.value)
        assert action not in error_msg

    def test_error_message_contains_no_input_text_value(self) -> None:
        """Error message for a too-long text must not contain it."""
        text = "c" * 501
        values: dict[str, str] = {
            **_VALID_NOTE_CREATE,
            "text": text,
        }
        with pytest.raises(EditError) as exc_info:
            check_values("note.create", values, _AREAS)
        error_msg = str(exc_info.value)
        assert text not in error_msg

    def test_error_message_contains_no_forbidden_char(self) -> None:
        """Error message for a forbidden char must not contain it."""
        values: dict[str, str] = {
            "type": "note",
            "title": "safe" + "\u200b",
            "area": "work",
        }
        with pytest.raises(EditError) as exc_info:
            check_values("note.create", values, _AREAS)
        error_msg = str(exc_info.value)
        assert "\u200b" not in error_msg
