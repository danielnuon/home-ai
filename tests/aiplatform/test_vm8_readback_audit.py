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


def test_whitespace_row_id_zero_callback_calls() -> None:
    """A whitespace-only row_id in the second row raises before any read_text call."""
    call_count = 0

    def counting_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        return "hello"

    notes = [
        ("cases", "r1", "rel-a", "hello"),
        ("cases", "   ", "rel-b", "world"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, counting_reader)
    assert exc_info.value.args[0] == "invalid migration entry"
    assert call_count == 0


def test_whitespace_rel_zero_callback_calls() -> None:
    """A whitespace-only rel in the second row raises before any read_text call."""
    call_count = 0

    def counting_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        return "hello"

    notes = [
        ("cases", "r1", "rel-a", "hello"),
        ("cases", "r2", "   ", "world"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, counting_reader)
    assert exc_info.value.args[0] == "invalid migration entry"
    assert call_count == 0


def test_non_string_text_zero_callback_calls() -> None:
    """A non-string rendered text in the second row raises before any read_text call."""
    call_count = 0

    def counting_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        return "hello"

    notes = [
        ("cases", "r1", "rel-a", "hello"),
        ("cases", "r2", "rel-b", None),
    ]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, counting_reader)
    assert exc_info.value.args[0] == "invalid migration entry"
    assert call_count == 0


def test_wrong_arity_zero_callback_calls() -> None:
    """A wrong-arity tuple in the second row raises before any read_text call."""
    call_count = 0

    def counting_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        return "hello"

    notes = [
        ("cases", "r1", "rel-a", "hello"),
        ("cases", "r2", "rel-b"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, counting_reader)
    assert exc_info.value.args[0] == "invalid migration entry"
    assert call_count == 0


def test_bad_type_zero_callback_calls() -> None:
    """A non-string table type in the second row raises before any read_text call."""
    call_count = 0

    def counting_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        return "hello"

    notes = [
        ("cases", "r1", "rel-a", "hello"),
        (123, "r2", "rel-b", "world"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, counting_reader)
    assert exc_info.value.args[0] == "invalid migration entry"
    assert call_count == 0


def test_callback_returns_none_raises() -> None:
    """A callback returning None raises MigrationError, not AttributeError."""
    call_count = 0

    def none_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        return None  # type: ignore[return-value]

    notes = [("cases", "r1", "rel-a", "hello")]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, none_reader)
    assert exc_info.value.args[0] == "invalid migration entry"
    assert call_count == 1


def test_callback_returns_int_raises() -> None:
    """A callback returning an int raises MigrationError."""
    call_count = 0

    def int_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        return 42  # type: ignore[return-value]

    notes = [("cases", "r1", "rel-a", "hello")]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, int_reader)
    assert exc_info.value.args[0] == "invalid migration entry"
    assert call_count == 1


def test_callback_raises_unicode_error_propagates() -> None:
    """A UnicodeError raised by the callback propagates unchanged."""
    call_count = 0

    def unicode_error_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        raise UnicodeError("callback unicode error")

    notes = [("cases", "r1", "rel-a", "hello")]
    with pytest.raises(UnicodeError):
        check_notes(notes, unicode_error_reader)
    assert call_count == 1


def test_callback_raises_value_error_propagates() -> None:
    """A ValueError raised by the callback propagates unchanged."""
    call_count = 0

    def value_error_reader(rel: str) -> str:
        nonlocal call_count
        call_count += 1
        raise ValueError("callback value error")

    notes = [("cases", "r1", "rel-a", "hello")]
    with pytest.raises(ValueError):
        check_notes(notes, value_error_reader)
    assert call_count == 1


def test_surrogate_in_expected_text_raises() -> None:
    """A surrogate in the expected text raises MigrationError."""
    notes = [("cases", "r1", "rel-a", "hello\udc00world")]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, _reader({}))
    assert exc_info.value.args[0] == "invalid migration entry"


def test_surrogate_in_readback_raises() -> None:
    """A surrogate in the readback text raises MigrationError."""
    mapping = {"rel-a": "hello\udc00world"}
    notes = [("cases", "r1", "rel-a", "hello")]
    with pytest.raises(MigrationError) as exc_info:
        check_notes(notes, _reader(mapping))
    assert exc_info.value.args[0] == "invalid migration entry"


def test_verify_readback_called_exactly_once() -> None:
    """Spy on verify_readback to assert exactly one call."""
    from unittest.mock import patch

    import aiplatform.vault.migration_check as mc

    mapping = {"rel-a": "hello"}
    notes = [("cases", "r1", "rel-a", "hello")]

    with patch.object(mc, "verify_readback", wraps=mc.verify_readback) as mock_verify:
        result = check_notes(notes, _reader(mapping))
        assert result["cases"] == 1
        assert mock_verify.call_count == 1
