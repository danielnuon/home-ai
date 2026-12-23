"""Tests for aiplatform.vault.migration_check.manifest.

Covers empty input, mixed valid entries, duplicate keys, rel collisions
(case and Unicode), unexpected tables, and empty fields.
"""

import pytest

from aiplatform.vault.migrate import FOLDERS, MigrationError
from aiplatform.vault.migration_check import manifest

_SENTINEL = "DO_NOT_ECHO"


def test_empty_input_returns_zeros() -> None:
    """An empty iterable yields zero counts for every folder."""
    result = manifest([])
    assert result == {key: 0 for key in FOLDERS}


def test_valid_entries_counted() -> None:
    """Valid entries increment the correct folder counts."""
    entries = [
        ("cases", "r1", "rel-a", "d1"),
        ("cases", "r2", "rel-b", "d2"),
        ("assets", "r3", "rel-c", "d3"),
    ]
    result = manifest(entries)
    assert result["cases"] == 2
    assert result["assets"] == 1
    assert result["obligations"] == 0
    assert result["projects"] == 0
    assert result["leads"] == 0


def test_same_id_in_two_tables_is_valid() -> None:
    """A row id reused across different tables is allowed."""
    entries = [
        ("cases", "r1", "rel-a", "d1"),
        ("assets", "r1", "rel-b", "d2"),
    ]
    result = manifest(entries)
    assert result["cases"] == 1
    assert result["assets"] == 1


def test_duplicate_table_row_id_raises() -> None:
    """Duplicate (table, row_id) raises MigrationError."""
    entries = [
        ("cases", "r1", "rel-a", "d1"),
        ("cases", "r1", "rel-b", "d2"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        manifest(entries)
    assert _SENTINEL not in str(exc_info.value)


def test_duplicate_rel_case_insensitive_raises() -> None:
    """Rel values that differ only in case are treated as duplicates."""
    entries = [
        ("cases", "r1", "Rel-A", "d1"),
        ("cases", "r2", "rel-a", "d2"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        manifest(entries)
    assert _SENTINEL not in str(exc_info.value)


def test_duplicate_rel_unicode_decomposed_raises() -> None:
    """Rel values that differ only by Unicode decomposition are duplicates."""
    # é as single character vs e + combining acute accent
    entries = [
        ("cases", "r1", "r\u00e9l", "d1"),
        ("cases", "r2", "re\u0301l", "d2"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        manifest(entries)
    assert _SENTINEL not in str(exc_info.value)


def test_unexpected_table_raises() -> None:
    """An unknown table name raises MigrationError."""
    entries = [("unknown", "r1", "rel-a", "d1")]
    with pytest.raises(MigrationError) as exc_info:
        manifest(entries)
    assert _SENTINEL not in str(exc_info.value)


def test_empty_row_id_raises() -> None:
    """An empty row id raises MigrationError."""
    entries = [("cases", "", "rel-a", "d1")]
    with pytest.raises(MigrationError) as exc_info:
        manifest(entries)
    assert _SENTINEL not in str(exc_info.value)


def test_empty_rel_raises() -> None:
    """An empty rel raises MigrationError."""
    entries = [("cases", "r1", "", "d1")]
    with pytest.raises(MigrationError) as exc_info:
        manifest(entries)
    assert _SENTINEL not in str(exc_info.value)


def test_all_folders_present_in_result() -> None:
    """Every key in FOLDERS appears in the result dict."""
    result = manifest([])
    for key in FOLDERS:
        assert key in result


def test_three_item_tuple_raises() -> None:
    """A three-item tuple raises MigrationError."""
    entries = [("cases", "r1", "rel-a")]
    with pytest.raises(MigrationError):
        manifest(entries)


def test_four_item_list_raises() -> None:
    """A four-item list (not a tuple) raises MigrationError."""
    entries = [["cases", "r1", "rel-a", "d1"]]
    with pytest.raises(MigrationError):
        manifest(entries)
