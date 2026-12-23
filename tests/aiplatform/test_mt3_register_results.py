"""Tests for record_scan: deterministic scan finding registration."""

from __future__ import annotations

import pytest

from aiplatform.jobs.maintenance_triage import record_scan
from aiplatform.maintenance.findings import FindingRecord


def _make_record(
    repo: str = "r1",
    rule: str = "rule-a",
    category: str = "security",
    title: str = "Test finding",
    location: str = "src/main.py",
) -> FindingRecord:
    """Build a FindingRecord with the given fields."""
    return FindingRecord(
        repo=repo,
        rule=rule,
        category=category,
        title=title,
        detail="detail",
        location=location,
        severity=5,
        confidence=8,
        blast_radius=3,
        effort=2,
        evidence=("e1",),
    )


def test_empty_records_returns_zero_counts() -> None:
    """An empty iterable yields (0, 0)."""
    new, existing = record_scan([], lambda r: ("id-0", True))
    assert new == 0
    assert existing == 0


def test_first_seen_order_single_record() -> None:
    """A single record is registered as new."""
    rec = _make_record()
    new, existing = record_scan([rec], lambda r: ("id-0", True))
    assert new == 1
    assert existing == 0


def test_fingerprint_duplicates_callback_called_once() -> None:
    """Duplicate fingerprints call the callback only once."""
    rec = _make_record()
    new, existing = record_scan([rec, rec], lambda r: ("id-0", False))
    assert new == 0
    assert existing == 1


def test_fingerprint_duplicates_with_changed_title() -> None:
    """Same fingerprint but different title: first-seen wins, callback called once."""
    rec1 = _make_record(title="Title A")
    rec2 = _make_record(title="Title B")
    assert rec1.fingerprint == rec2.fingerprint
    new, existing = record_scan([rec1, rec2], lambda r: ("id-0", True))
    assert new == 1
    assert existing == 0


def test_differing_location_different_fingerprints() -> None:
    """Different location produces different fingerprints, both new."""
    rec1 = _make_record(location="src/a.py")
    rec2 = _make_record(location="src/b.py")
    assert rec1.fingerprint != rec2.fingerprint
    new, existing = record_scan([rec1, rec2], lambda r: ("id-0", True))
    assert new == 2
    assert existing == 0


def test_differing_category_different_fingerprints() -> None:
    """Different category produces different fingerprints, both new."""
    rec1 = _make_record(category="security")
    rec2 = _make_record(category="performance")
    assert rec1.fingerprint != rec2.fingerprint
    new, existing = record_scan([rec1, rec2], lambda r: ("id-0", True))
    assert new == 2
    assert existing == 0


def test_mixed_callback_returns() -> None:
    """Callback returning mixed True/False counts correctly."""
    rec1 = _make_record()
    rec2 = _make_record(rule="rule-b")
    rec3 = _make_record()  # same fingerprint as rec1
    call_count = 0

    def counting_callback(r: FindingRecord) -> tuple[str, bool]:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return ("id-0", True)
        return ("id-1", False)

    new, existing = record_scan([rec1, rec2, rec3], counting_callback)
    assert new == 1
    assert existing == 1
    assert call_count == 2  # only unique fingerprints


def test_callback_exception_stops_further_calls() -> None:
    """An exception from the callback stops processing immediately."""
    rec1 = _make_record()
    rec2 = _make_record(rule="rule-b")

    def failing_callback(r: FindingRecord) -> tuple[str, bool]:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        record_scan([rec1, rec2], failing_callback)


def test_callback_exception_no_partial_count() -> None:
    """Exception means no records after it are processed."""
    rec1 = _make_record()
    rec2 = _make_record(rule="rule-b")
    rec3 = _make_record(rule="rule-c")

    call_count = 0

    def counting_callback(r: FindingRecord) -> tuple[str, bool]:
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise ValueError("stop here")
        return ("id", True)

    with pytest.raises(ValueError, match="stop here"):
        record_scan([rec1, rec2, rec3], counting_callback)

    assert call_count == 2
