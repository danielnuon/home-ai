"""Tests for aiplatform.vault.migration_check.verify_readback.

Covers empty input, one-shot iterators, reordering, id/digest swaps,
path case-only change, extra, missing, duplicate, short/non-hex digest,
and ensures errors do not include a sentinel.
"""

import pytest

from aiplatform.vault.migrate import FOLDERS, MigrationError
from aiplatform.vault.migration_check import verify_readback

_SENTINEL = "DO_NOT_ECHO"


def test_empty_input_returns_zeros() -> None:
    """An empty iterable yields zero counts for every folder."""
    result = verify_readback([], [])
    assert result == {key: 0 for key in FOLDERS}


def test_valid_entries_match() -> None:
    """Matching entries return correct per-table counts."""
    entries = [
        ("cases", "r1", "rel-a", "a" * 64),
        ("assets", "r2", "rel-b", "b" * 64),
    ]
    result = verify_readback(entries, entries)
    assert result["cases"] == 1
    assert result["assets"] == 1


def test_reordering_is_ignored() -> None:
    """Entries in different order are treated as equal."""
    expected = [
        ("cases", "r1", "rel-a", "a" * 64),
        ("assets", "r2", "rel-b", "b" * 64),
    ]
    observed = [
        ("assets", "r2", "rel-b", "b" * 64),
        ("cases", "r1", "rel-a", "a" * 64),
    ]
    result = verify_readback(expected, observed)
    assert result["cases"] == 1
    assert result["assets"] == 1


def test_one_shot_iterators() -> None:
    """Generator inputs are consumed exactly once."""

    def gen(entries):
        yield from entries

    entries = [
        ("cases", "r1", "rel-a", "a" * 64),
    ]
    result = verify_readback(gen(entries), gen(entries))
    assert result["cases"] == 1


def test_id_digest_swap_raises() -> None:
    """Swapping row_id and digest raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "a" * 64)]
    observed = [("cases", "a" * 64, "rel-a", "r1")]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_path_case_only_change_raises() -> None:
    """A rel value differing only in case raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "a" * 64)]
    observed = [("cases", "r1", "REL-A", "a" * 64)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_extra_entry_raises() -> None:
    """An extra entry in observed raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "a" * 64)]
    observed = [
        ("cases", "r1", "rel-a", "a" * 64),
        ("cases", "r2", "rel-b", "b" * 64),
    ]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_missing_entry_raises() -> None:
    """A missing entry in observed raises MigrationError."""
    expected = [
        ("cases", "r1", "rel-a", "a" * 64),
        ("cases", "r2", "rel-b", "b" * 64),
    ]
    observed = [("cases", "r1", "rel-a", "a" * 64)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_duplicate_in_expected_raises() -> None:
    """Duplicate entries in expected raise MigrationError."""
    entries = [
        ("cases", "r1", "rel-a", "a" * 64),
        ("cases", "r1", "rel-a", "a" * 64),
    ]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(entries, entries)
    assert _SENTINEL not in str(exc_info.value)


def test_short_digest_raises() -> None:
    """A digest shorter than 64 hex chars raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "a" * 63)]
    observed = [("cases", "r1", "rel-a", "a" * 63)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_non_hex_digest_raises() -> None:
    """A digest with non-hex characters raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "g" * 64)]
    observed = [("cases", "r1", "rel-a", "g" * 64)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_uppercase_hex_digest_raises() -> None:
    """An uppercase hex digest raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "A" * 64)]
    observed = [("cases", "r1", "rel-a", "A" * 64)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_equal_counts_with_swapped_ids() -> None:
    """Swapping row_ids between entries with equal counts raises."""
    expected = [
        ("cases", "r1", "rel-a", "a" * 64),
        ("cases", "r2", "rel-b", "b" * 64),
    ]
    observed = [
        ("cases", "r2", "rel-a", "a" * 64),
        ("cases", "r1", "rel-b", "b" * 64),
    ]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_none_digest_raises() -> None:
    """A None digest raises MigrationError."""
    expected = [("cases", "r1", "rel-a", None)]
    observed = [("cases", "r1", "rel-a", None)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_none_digest_observed_raises() -> None:
    """A None digest in observed raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "a" * 64)]
    observed = [("cases", "r1", "rel-a", None)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_bytes_digest_raises() -> None:
    """A bytes digest raises MigrationError."""
    expected = [("cases", "r1", "rel-a", b"a" * 64)]
    observed = [("cases", "r1", "rel-a", b"a" * 64)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_malformed_tuple_too_few_raises() -> None:
    """A tuple with too few elements raises MigrationError."""
    expected = [("cases", "r1", "rel-a")]
    observed = [("cases", "r1", "rel-a")]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_malformed_tuple_too_many_raises() -> None:
    """A tuple with too many elements raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "a" * 64, "extra")]
    observed = [("cases", "r1", "rel-a", "a" * 64, "extra")]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_whitespace_row_id_raises() -> None:
    """A whitespace-only row_id raises MigrationError."""
    expected = [("cases", "   ", "rel-a", "a" * 64)]
    observed = [("cases", "   ", "rel-a", "a" * 64)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_whitespace_rel_raises() -> None:
    """A whitespace-only rel raises MigrationError."""
    expected = [("cases", "r1", "   ", "a" * 64)]
    observed = [("cases", "r1", "   ", "a" * 64)]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)


def test_digest_ending_in_newline_raises() -> None:
    """A digest ending in a newline raises MigrationError."""
    expected = [("cases", "r1", "rel-a", "a" * 63 + "\n")]
    observed = [("cases", "r1", "rel-a", "a" * 63 + "\n")]
    with pytest.raises(MigrationError) as exc_info:
        verify_readback(expected, observed)
    assert _SENTINEL not in str(exc_info.value)
