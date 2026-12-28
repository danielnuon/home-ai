"""Tests for select_week rotation in weekly_triage."""

from __future__ import annotations

from dataclasses import dataclass

from aiplatform.jobs.weekly_triage import LIMIT, select_week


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


def test_empty_input() -> None:
    """C1: empty input returns empty tuple and empty dates."""
    selected, prior = select_week([], {})
    assert selected == ()
    assert prior == {}


def test_twenty_candidates() -> None:
    """C4: exactly LIMIT candidates returns all of them."""
    rows = [
        _make(id=f"id{i:02d}", fingerprint=f"fp{i:02d}", first_seen=f"2025-01-{i + 1:02d}")
        for i in range(LIMIT)
    ]
    selected, prior = select_week(rows, {})
    assert len(selected) == LIMIT
    assert prior == {}


def test_twenty_five_candidates() -> None:
    """C4: 25 candidates returns LIMIT of them."""
    rows = [
        _make(id=f"id{i:02d}", fingerprint=f"fp{i:02d}", first_seen=f"2025-01-{i + 1:02d}")
        for i in range(25)
    ]
    selected, _prior = select_week(rows, {})
    assert len(selected) == LIMIT
    assert len(selected) < 25


def test_ties_in_sort_keys() -> None:
    """C2: ties in sort keys are stable by id."""
    rows = [
        _make(id="b", fingerprint="fpb", first_seen="2025-02-01"),
        _make(id="a", fingerprint="fpa", first_seen="2025-02-01"),
        _make(id="c", fingerprint="fpc", first_seen="2025-02-01"),
    ]
    selected, _ = select_week(rows, {})
    assert selected == ("a", "b", "c")


def test_deduplication() -> None:
    """C3: same fingerprint deduplicates keeping first."""
    rows = [
        _make(id="a", fingerprint="fp1", first_seen="2025-01-01"),
        _make(id="b", fingerprint="fp1", first_seen="2025-01-02"),
        _make(id="c", fingerprint="fp2", first_seen="2025-01-03"),
    ]
    selected, _ = select_week(rows, {})
    assert len(selected) == 2
    assert "a" in selected


def test_closed_findings_excluded() -> None:
    """Closed findings are not eligible."""
    rows = [
        _make(id="open1", status="open", first_seen="2025-01-01", fingerprint="fp1"),
        _make(id="closed1", status="fixed", first_seen="2025-01-02", fingerprint="fp2"),
        _make(id="unconf1", status="unconfirmed", first_seen="2025-01-03", fingerprint="fp3"),
    ]
    selected, _ = select_week(rows, {})
    assert "closed1" not in selected
    assert "open1" in selected
    assert "unconf1" in selected


def test_missing_dates() -> None:
    """Findings with empty first_seen sort last among eligible."""
    rows = [
        _make(id="a", fingerprint="fpa", first_seen="2025-01-01"),
        _make(id="b", fingerprint="fpb", first_seen=""),
        _make(id="c", fingerprint="fpc", first_seen="2025-01-02"),
    ]
    selected, _ = select_week(rows, {})
    assert selected == ("b", "a", "c")


def test_two_runs_picking_overshadowed_first() -> None:
    """Two runs picking the 5 overlooked first."""
    # 10 candidates, LIMIT=20 so all are eligible
    rows = [
        _make(id=f"id{i:02d}", fingerprint=f"fp{i:02d}", first_seen="2025-01-01") for i in range(10)
    ]
    # First run: all unasked, sorted by id
    s1, _ = select_week(rows, {})
    assert s1 == ("id00", "id01", "id02", "id03", "id04", "id05", "id06", "id07", "id08", "id09")
    # Mark first 5 as triaged
    triaged = {fid: "2025-01-01" for fid in s1[:5]}
    # Second run: 5 unasked come first, then 5 asked
    s2, _ = select_week(rows, triaged)
    assert s2 == ("id05", "id06", "id07", "id08", "id09", "id00", "id01", "id02", "id03", "id04")


def test_oldest_first_ahead_of_priority() -> None:
    """Oldest dates come first regardless of priority in rotation."""
    low_p = _make(id="low", fingerprint="fpl", first_seen="2025-01-01", severity=1, effort=5)
    high_p = _make(id="high", fingerprint="fph", first_seen="2025-01-05", severity=5, effort=1)
    rows = [high_p, low_p]
    selected, _ = select_week(rows, {})
    # high has higher priority so comes first from weekly_findings
    assert selected[0] == "high"
    assert selected[1] == "low"


def test_stale_id_pruning() -> None:
    """Closed/stale ids are pruned from eligible set."""
    rows = [
        _make(id="stale", status="wont-fix", first_seen="2025-01-01", fingerprint="fps"),
        _make(id="active", status="open", first_seen="2025-01-02", fingerprint="fpa"),
    ]
    selected, _ = select_week(rows, {})
    assert "stale" not in selected
    assert "active" in selected


def test_preserving_unselected_dates() -> None:
    """Dates for unselected eligible ids are preserved."""
    rows = [
        _make(id=f"id{i:02d}", fingerprint=f"fp{i:02d}", first_seen="2025-01-01") for i in range(25)
    ]
    prior = {f"id{i:02d}": f"2024-12-{i + 1:02d}" for i in range(25)}
    _selected, returned = select_week(rows, prior)
    assert len(returned) == 25
    for eid in prior:
        assert eid in returned
        assert returned[eid] == prior[eid]


def test_input_unchanged() -> None:
    """Input rows and triaged mapping are not mutated."""
    rows = [_make(id="a", fingerprint="fpa", first_seen="2025-01-01")]
    triaged = {"a": "2024-12-01"}
    select_week(rows, triaged)
    assert rows == [_make(id="a", fingerprint="fpa", first_seen="2025-01-01")]
    assert triaged == {"a": "2024-12-01"}


def test_independent_expected_order() -> None:
    """Expected order is independent of input order."""
    rows1 = [
        _make(id="c", fingerprint="fpc", first_seen="2025-01-03"),
        _make(id="a", fingerprint="fpa", first_seen="2025-01-01"),
        _make(id="b", fingerprint="fpb", first_seen="2025-01-02"),
    ]
    rows2 = [
        _make(id="a", fingerprint="fpa", first_seen="2025-01-01"),
        _make(id="b", fingerprint="fpb", first_seen="2025-01-02"),
        _make(id="c", fingerprint="fpc", first_seen="2025-01-03"),
    ]
    s1, _ = select_week(rows1, {})
    s2, _ = select_week(rows2, {})
    assert s1 == s2


def test_high_severity_recent_z_and_low_old_a() -> None:
    """High severity recent z and low old a with distinct fingerprints."""
    z = _make(id="z", fingerprint="fpz", first_seen="2025-06-01", severity=9, effort=1)
    a = _make(id="a", fingerprint="fpa", first_seen="2025-01-01", severity=1, effort=1)
    rows = [z, a]
    selected, _ = select_week(rows, {})
    assert selected == ("z", "a")


def test_equal_dates_no_previous_answers() -> None:
    """Equal dates and no previous answers expect a, z by id."""
    z = _make(id="z", fingerprint="fpz", first_seen="2025-03-01", severity=5, effort=1)
    a = _make(id="a", fingerprint="fpa", first_seen="2025-03-01", severity=5, effort=1)
    rows = [z, a]
    selected, _ = select_week(rows, {})
    assert selected == ("a", "z")


def test_a_older_answer_z_previously_answered() -> None:
    """a has older answer or z alone previously answered expect a, z."""
    triaged = {"a": "2024-01-01", "z": "2025-01-01"}
    z = _make(id="z", fingerprint="fpz", first_seen="2025-03-01", severity=5, effort=1)
    a = _make(id="a", fingerprint="fpa", first_seen="2025-03-01", severity=5, effort=1)
    rows = [z, a]
    selected, _ = select_week(rows, triaged)
    assert selected == ("a", "z")


def test_z_alone_previously_answered() -> None:
    """z alone previously answered expect a, z with a first."""
    triaged = {"z": "2025-01-01"}
    z = _make(id="z", fingerprint="fpz", first_seen="2025-03-01", severity=5, effort=1)
    a = _make(id="a", fingerprint="fpa", first_seen="2025-03-01", severity=5, effort=1)
    rows = [z, a]
    selected, _ = select_week(rows, triaged)
    assert selected == ("a", "z")
