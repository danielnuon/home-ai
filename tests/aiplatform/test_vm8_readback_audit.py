"""Tests for aiplatform.vault.migration_check.check_notes.

Covers empty input, reordered entries, a single newline difference,
distinct non-ASCII content, missing key, and a duplicate destination
after a valid first row causing zero callback calls.
"""

import pytest

from aiplatform.vault.migrate import FOLDERS, MigrationError
from aiplatform.vault.migration_check import check_notes


def _reader(mapping: dict[str, str]):
    """Return a read_text callable backed by *mapping*."""

    def read_text(rel: str) -> str:
        return mapping[rel]

    return read_text


def test_empty_input_returns_zero_counts() -> None:
    """An empty iterable yields zero counts for every folder."""
    result = check_notes([], _reader({}))
    assert result == {key: 0 for key in FOLDERS}


def test_reordered_entries() -> None:
    """Entries in any order are verified correctly."""
    mapping = {
        "rel-b": "world",
        "rel-a": "hello",
    }
    notes = [
        ("cases", "r1", "rel-a", "hello"),
        ("assets", "r2", "rel-b", "world"),
    ]
    result = check_notes(notes, _reader(mapping))
    assert result["cases"] == 1
    assert result["assets"] == 1


def test_single_newline_difference() -> None:
    """A single newline difference causes verify_readback to raise."""
    mapping = {"rel-a": "hello\n"}
    notes = [("cases", "r1", "rel-a", "hello")]
    with pytest.raises(MigrationError):
        check_notes(notes, _reader(mapping))


def test_non_ascii_content() -> None:
    """Distinct non-ASCII content is handled via UTF-8 encoding."""
    text = "héllo wörld 🌍"
    mapping = {"rel-a": text}
    notes = [("cases", "r1", "rel-a", text)]
    result = check_notes(notes, _reader(mapping))
    assert result["cases"] == 1


def test_missing_key_raises() -> None:
    """A missing rel key in the reader raises the underlying exception."""
    mapping: dict[str, str] = {}
    notes = [("cases", "r1", "rel-a", "hello")]
    with pytest.raises(KeyError):
        check_notes(notes, _reader(mapping))


def test_duplicate_destination_zero_callback_calls() -> None:
    """A duplicate rel after a valid first row raises before any read_text call."""
    call_count = 0

    def counting_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        return "hello"

    notes = [
        ("cases", "r1", "rel-a", "hello"),
        ("cases", "r2", "rel-a", "hello"),
    ]
    with pytest.raises(MigrationError):
        check_notes(notes, counting_reader)
    assert call_count == 0
