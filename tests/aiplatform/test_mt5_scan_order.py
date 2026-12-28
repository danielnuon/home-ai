"""Tests for scan_batch: order, bogus exits, dedup and exception boundaries."""

from __future__ import annotations

from aiplatform.jobs.scan_batch import Check, checks, scan_batch
from aiplatform.maintenance.findings import FindingRecord

DEFAULTS = dict(
    repo="main",
    rule="R1",
    category="style",
    title="Test finding",
    detail="detail",
    location="src/x.py",
    severity=3,
    confidence=80,
    blast_radius=1,
    effort=2,
    evidence=(),
)


def _make_record(**overrides: object) -> FindingRecord:
    """Build a FindingRecord with defaults overridden by *overrides*."""
    fields = DEFAULTS | overrides  # type: ignore[arg-type]
    return FindingRecord(**fields)


def test_runner_sees_checks_once_in_order() -> None:
    """The runner receives every check exactly once in checks() order."""
    order: list[str] = []

    def runner(check: Check) -> tuple[int, tuple[FindingRecord, ...]]:
        order.append(check.name)
        return (0, ())

    scan_batch(runner)
    assert order == [c.name for c in checks()]


def test_oserror_first_check_only_first_untrustworthy() -> None:
    """OSError on first check marks only that check; marker absent in repr."""

    def runner(check: Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "ruff":
            raise OSError("made-up marker")
        return (0, ())

    findings, untrustworthy = scan_batch(runner)
    assert findings == ()
    assert untrustworthy == ("ruff",)
    result_repr = repr((findings, untrustworthy))
    assert "made-up marker" not in result_repr


def _run_with_bogus(bogus: object) -> tuple[tuple[FindingRecord, ...], tuple[str, ...]]:
    """Run scan_batch with a bogus exit code and return results."""
    r1 = _make_record(rule="R1", location="src/a.py")

    def runner(check: Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return (bogus, (r1,))  # type: ignore[arg-type]

    return scan_batch(runner)


def test_bogus_exit_no_finding_retained() -> None:
    """A bogus exit code with a finding retains nothing and marks all untrustworthy."""
    bogus_values: list[object] = [True, False, 1.0, -1, "1"]

    for bogus in bogus_values:
        findings, untrustworthy = _run_with_bogus(bogus)
        assert findings == ()
        assert untrustworthy == tuple(c.name for c in checks())


def test_dedup_same_rule_location_different_title_detail() -> None:
    """Two records with same rule and location but different title/detail deduplicate."""
    r1 = _make_record(rule="R1", location="src/a.py", title="First", detail="detail1")
    r2 = _make_record(rule="R1", location="src/a.py", title="Second", detail="detail2")

    def runner(check: Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "ruff":
            return (0, (r1,))
        if check.name == "mypy":
            return (0, (r2,))
        return (0, ())

    findings, _ = scan_batch(runner)
    assert findings == (r1,)
    assert findings[0].title == "First"
    assert findings[0].detail == "detail1"
