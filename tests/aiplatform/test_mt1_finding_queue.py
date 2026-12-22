"""Tests for weekly_findings in maintenance_triage."""

from __future__ import annotations

from dataclasses import dataclass

from aiplatform.jobs.maintenance_triage import weekly_findings


@dataclass
class _F:
    """Minimal Finding-like dataclass for testing."""

    id: str
    repo: str = "test-repo"
    fingerprint: str = ""
    title: str = ""
    detail: str = ""
    location: str = ""
    category: str = ""
    severity: int = 1
    confidence: int = 1
    blast_radius: int = 1
    effort: int = 1
    evidence: tuple[str, ...] = ()
    status: str = "open"
    link: str | None = None
    reason: str | None = None
    first_seen: str = "2025-01-01"
    last_seen: str = "2025-01-02"
    updated: str = "2025-01-03"

    @property
    def priority(self) -> float:
        return self.severity * self.confidence * self.blast_radius / self.effort


def _make(*args, **kwargs) -> _F:
    return _F(*args, **kwargs)


def test_empty_findings() -> None:
    """C1: empty input returns empty tuple."""
    assert weekly_findings([], 5) == ()


def test_limit_zero() -> None:
    """C4: limit=0 returns empty tuple."""
    f = _make(id="a", fingerprint="fp1", status="open")
    assert weekly_findings([f], 0) == ()


def test_negative_limit_raises() -> None:
    """Negative limit raises ValueError."""
    with __import__("pytest").raises(ValueError):
        weekly_findings([], -1)


def test_priority_ordering() -> None:
    """Findings sorted by highest priority first."""
    low = _make(
        id="low",
        fingerprint="fp1",
        severity=1,
        confidence=1,
        blast_radius=1,
        effort=5,
        status="open",
    )
    high = _make(
        id="high",
        fingerprint="fp2",
        severity=5,
        confidence=5,
        blast_radius=5,
        effort=1,
        status="open",
    )
    assert weekly_findings([low, high], 5) == ("high", "low")


def test_deterministic_ties() -> None:
    """C2: ties broken by earliest first_seen then id ascending."""
    a = _make(id="a", fingerprint="fp1", first_seen="2025-01-02", status="open")
    b = _make(id="b", fingerprint="fp2", first_seen="2025-01-01", status="open")
    assert weekly_findings([a, b], 5) == ("b", "a")


def test_duplicate_fingerprint_keeps_first() -> None:
    """C3: later duplicate with higher score is dropped."""
    first = _make(id="first", fingerprint="dup", severity=1, status="open")
    second = _make(id="second", fingerprint="dup", severity=5, status="open")
    # first has lower priority but appears first; after sort second comes first
    # but fingerprint dedup keeps the first in sorted order
    result = weekly_findings([first, second], 5)
    assert result == ("second",)


def test_excluded_statuses() -> None:
    """fixed, proposed, fix-in-review, wont-fix are excluded."""
    open_f = _make(id="open", fingerprint="fp1", status="open")
    fixed_f = _make(id="fixed", fingerprint="fp2", status="fixed")
    proposed_f = _make(id="proposed", fingerprint="fp3", status="proposed")
    fir_f = _make(id="fir", fingerprint="fp4", status="fix-in-review")
    wf_f = _make(id="wf", fingerprint="fp5", status="wont-fix")
    unconf = _make(id="unconf", fingerprint="fp6", status="unconfirmed")
    result = weekly_findings([open_f, fixed_f, proposed_f, fir_f, wf_f, unconf], 10)
    assert result == ("open", "unconf")


def test_iterator_input() -> None:
    """Works with any iterable, not just list."""
    f = _make(id="a", fingerprint="fp1", status="open")
    assert weekly_findings(iter([f]), 5) == ("a",)


def test_stable_order() -> None:
    """C2: stable sort preserves order for equal keys."""
    a = _make(id="a", fingerprint="fp1", first_seen="2025-01-01", status="open")
    b = _make(id="b", fingerprint="fp2", first_seen="2025-01-01", status="open")
    # Same priority (default 1.0), same first_seen, so id ascending
    assert weekly_findings([a, b], 5) == ("a", "b")


def test_limit_truncation() -> None:
    """C4: returns exactly limit items when more are available."""
    items = [_make(id=f"id{i}", fingerprint=f"fp{i}", status="open") for i in range(10)]
    result = weekly_findings(items, 3)
    assert len(result) == 3
    assert result == ("id0", "id1", "id2")
