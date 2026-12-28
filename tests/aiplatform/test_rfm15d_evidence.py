"""Tests for proven_test: exact-match evidence requirement.

Verifies that proven_test returns the failing test only when the
scanner's evidence contains the exact failing_test string.
"""

from dataclasses import FrozenInstanceError, replace

import pytest

from aiplatform.jobs.triage_reply import Verdict, proven_test
from aiplatform.maintenance.findings import Finding

FINDING = Finding(
    id="test-find-001",
    repo="test-repo",
    fingerprint="abc123",
    title="Test finding",
    detail="Test detail",
    location="tests/example.py",
    category="bug",
    severity=3,
    confidence=4,
    blast_radius=2,
    effort=2,
    evidence=(),
    status="open",
    link=None,
    reason=None,
    first_seen="2025-01-01",
    last_seen="2025-01-01",
    updated="2025-01-01",
)


def _make_verdict(
    failing_test: str,
    real: bool = True,
    recommendation: str = "fix it",
) -> Verdict:
    """Build a Verdict with the given failing_test."""
    return Verdict(
        real=real,
        failing_test=failing_test,
        recommendation=recommendation,
    )


def test_absent_from_evidence_returns_empty() -> None:
    """failing_test starts with location but is absent from evidence."""
    verdict = _make_verdict("tests/example.py::test_missing")
    result = proven_test(FINDING, verdict)
    assert result == ""


def test_empty_evidence_returns_empty() -> None:
    """Empty evidence tuple yields empty string."""
    verdict = _make_verdict("tests/example.py::test_something")
    finding = replace(FINDING, evidence=())
    result = proven_test(finding, verdict)
    assert result == ""


def test_different_name_in_same_file_returns_empty() -> None:
    """Different test name in the same file is not in evidence."""
    verdict = _make_verdict("tests/example.py::test_other")
    finding = replace(FINDING, evidence=("tests/example.py::test_different",))
    result = proven_test(finding, verdict)
    assert result == ""


def test_substring_of_longer_line_returns_empty() -> None:
    """Matching text as substring of a longer line is not exact."""
    verdict = _make_verdict("tests/example.py::test_ok")
    finding = replace(FINDING, evidence=("prefix tests/example.py::test_ok suffix",))
    result = proven_test(finding, verdict)
    assert result == ""


def test_prefix_only_lookalike_returns_empty() -> None:
    """Prefix-only lookalike in evidence is not exact."""
    verdict = _make_verdict("tests/example.py::test_ok")
    finding = replace(FINDING, evidence=("tests/example.py::test_ok_extra",))
    result = proven_test(finding, verdict)
    assert result == ""


def test_exact_match_second_evidence_returns_full_id() -> None:
    """Exact match as the second evidence entry returns the full id."""
    expected = "tests/example.py::test_found"
    finding = replace(FINDING, evidence=("tests/example.py::test_first", expected))
    verdict = _make_verdict(expected)
    result = proven_test(finding, verdict)
    assert result == expected


def test_real_false_returns_empty() -> None:
    """real=False on the same evidence yields empty string."""
    expected = "tests/example.py::test_found"
    finding = replace(FINDING, evidence=("tests/example.py::test_first", expected))
    verdict = _make_verdict(expected, real=False)
    result = proven_test(finding, verdict)
    assert result == ""


def test_real_false_raises_frozen_instance_error() -> None:
    """Changing verdict.real raises FrozenInstanceError via setattr."""
    verdict = _make_verdict("tests/example.py::test_ok")
    with pytest.raises(FrozenInstanceError):
        verdict.real = True


def test_wrong_category_returns_empty() -> None:
    """Category is not bug so proven_test returns empty string."""
    verdict = _make_verdict("tests/example.py::test_something")
    finding = replace(FINDING, category="feature")
    result = proven_test(finding, verdict)
    assert result == ""


def test_empty_failing_test_returns_empty() -> None:
    """Empty failing_test string returns empty string."""
    verdict = _make_verdict("")
    finding = replace(FINDING, evidence=("tests/example.py::test_something",))
    result = proven_test(finding, verdict)
    assert result == ""


def test_location_mismatch_returns_empty() -> None:
    """failing_test does not start with location:: returns empty."""
    verdict = _make_verdict("tests/other.py::test_something")
    result = proven_test(FINDING, verdict)
    assert result == ""
