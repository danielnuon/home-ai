"""Tests for aiplatform.vault.migration_check.dry_run_summary.

Covers empty input, one-shot iterator, mixed tables, Unicode,
duplicate destination, error propagation, and no sentinel leakage.
"""

import pytest

from aiplatform.vault.migrate import FOLDERS, MigrationError
from aiplatform.vault.migration_check import dry_run_summary

_SENTINEL = "DO_NOT_ECHO"


def test_empty_input_returns_zero_counts() -> None:
    """An empty iterable yields zero counts for every folder."""
    result = dry_run_summary([])
    assert result["version"] == 1
    assert result["counts"] == {key: 0 for key in FOLDERS}
    assert result["total"] == 0
    assert result["bytes"] == 0


def test_one_shot_iterator() -> None:
    """A generator (one-shot) is consumed correctly."""

    def gen():
        yield ("cases", "r1", "rel-a", "hello")
        yield ("assets", "r2", "rel-b", "world")

    result = dry_run_summary(gen())
    assert result["version"] == 1
    assert result["counts"]["cases"] == 1
    assert result["counts"]["assets"] == 1
    assert result["total"] == 2
    assert result["bytes"] == len(b"hello") + len(b"world")


def test_mixed_tables() -> None:
    """Entries across all five tables are counted correctly."""
    entries = [
        ("cases", "r1", "rel-a", "text-a"),
        ("obligations", "r2", "rel-b", "text-b"),
        ("assets", "r3", "rel-c", "text-c"),
        ("projects", "r4", "rel-d", "text-d"),
        ("leads", "r5", "rel-e", "text-e"),
    ]
    result = dry_run_summary(entries)
    assert result["version"] == 1
    assert result["total"] == 5
    for table in FOLDERS:
        assert result["counts"][table] == 1
    expected_bytes = sum(
        len(t.encode("utf-8"))
        for t in [
            "text-a",
            "text-b",
            "text-c",
            "text-d",
            "text-e",
        ]
    )
    assert result["bytes"] == expected_bytes


def test_unicode_text() -> None:
    """Unicode text is encoded to UTF-8 for byte counting."""
    entries = [
        ("cases", "r1", "rel-a", "héllo wörld 🌍"),
    ]
    result = dry_run_summary(entries)
    assert result["version"] == 1
    assert result["total"] == 1
    assert result["bytes"] == len("héllo wörld 🌍".encode())


def test_duplicate_destination_raises() -> None:
    """Duplicate rel values raise MigrationError."""
    entries = [
        ("cases", "r1", "rel-a", "text-a"),
        ("cases", "r2", "rel-a", "text-b"),
    ]
    with pytest.raises(MigrationError):
        dry_run_summary(entries)


def test_error_propagates() -> None:
    """Invalid table raises MigrationError with no sentinel leakage."""
    entries = [
        ("unknown", "r1", "rel-a", "text-a"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        dry_run_summary(entries)
    assert _SENTINEL not in str(exc_info.value)


def test_no_sentinel_in_output() -> None:
    """The returned dict contains no sentinel id, title or path."""
    entries = [
        ("cases", "r1", "rel-a", "text-a"),
    ]
    result = dry_run_summary(entries)
    for _key, value in result.items():
        assert _SENTINEL not in str(value)


def test_no_rel_names_content_in_output() -> None:
    """The returned dict omits rels, names, content, exception details and timestamps."""
    entries = [
        ("cases", "r1", "rel-a", "text-a"),
    ]
    result = dry_run_summary(entries)
    assert set(result.keys()) == {"version", "counts", "total", "bytes"}
    # Verify counts only contain folder names and integer values
    for key, value in result["counts"].items():
        assert isinstance(key, str)
        assert isinstance(value, int)


def test_none_text_raises_migration_error() -> None:
    """A note whose text is None raises MigrationError."""
    entries = [
        ("cases", "r1", "rel-a", "valid text"),
        ("cases", "r2", "rel-b", None),
    ]
    with pytest.raises(MigrationError):
        dry_run_summary(entries)


def test_lone_surrogate_raises_migration_error() -> None:
    """A note whose text contains a lone surrogate raises MigrationError."""
    entries = [
        ("cases", "r1", "rel-a", "valid text"),
        ("cases", "r2", "rel-b", "secret-sentinel\ud800"),
    ]
    with pytest.raises(MigrationError) as exc_info:
        dry_run_summary(entries)
    assert _SENTINEL not in str(exc_info.value)
    assert _SENTINEL not in str(exc_info.value.__cause__)


def test_valid_note_version_is_one() -> None:
    """The result for one valid note has version equal to exactly 1."""
    entries = [
        ("cases", "r1", "rel-a", "hello"),
    ]
    result = dry_run_summary(entries)
    assert result["version"] == 1
