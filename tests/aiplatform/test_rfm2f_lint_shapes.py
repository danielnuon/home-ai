"""Tests for _RUFF_LINE regex shape validation."""

from __future__ import annotations

from aiplatform.jobs.scan_parse import ruff_records


def _make_ruff_lines(lines: list[str]) -> str:
    """Join lines into a ruff-style output string."""
    return "\n".join(lines) + "\n" if lines else ""


class TestCodeShapeValidation:
    """Only [A-Z]+[0-9]+ or invalid-syntax: codes are accepted."""

    def test_valid_e501_code(self) -> None:
        """E501 is accepted as a valid code."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501 line too long",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "ruff:E501"

    def test_valid_s105_code(self) -> None:
        """S105 is accepted as a valid code."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: S105 password",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "ruff:S105"

    def test_valid_ruf100_code(self) -> None:
        """RUF100 is accepted as a valid code."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: RUF100 unused noqa",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "ruff:RUF100"

    def test_invalid_syntax_code(self) -> None:
        """invalid-syntax: is accepted as a valid code."""
        text = _make_ruff_lines(
            [
                "a.py:3:5: invalid-syntax: Expected ')'",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "ruff:invalid-syntax"
        assert records[0].category == "bug"

    def test_word_without_space_rejected(self) -> None:
        """A code word without a space before the message is rejected."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501line too long",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 0

    def test_note_without_space_rejected(self) -> None:
        """A note-like entry without proper code shape is rejected."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: note this is a note",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 0

    def test_code_with_missing_space_rejected(self) -> None:
        """Code followed by message without space is rejected."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501message without space",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 0

    def test_starspace_stripped_from_title(self) -> None:
        """[*] before message is removed from title for valid fixable diagnostic."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: F401 [*] unused import",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].title == "unused import"
        assert "[" not in records[0].title
        assert "*" not in records[0].title

    def test_invalid_code_rejected(self) -> None:
        """A code that does not match [A-Z]+[0-9]+ is rejected."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: 123 invalid numeric code",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 0

    def test_empty_message_rejected(self) -> None:
        """A line with no message after the code is rejected."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 0
