"""Tests for scan_batch.run: register candidate collection from offline checks."""

from __future__ import annotations

import pytest

from aiplatform.jobs import scan_batch
from aiplatform.jobs.scan_batch import FindingRecord, run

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


def _all_ok(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
    """Default runner that succeeds with no findings."""
    return (0, ())


def test_all_checks_succeed_with_findings() -> None:
    """All checks succeed and findings are collected in first-seen order."""
    r1 = _make_record(rule="R1", location="src/a.py")
    r2 = _make_record(rule="R2", location="src/b.py")
    r3 = _make_record(rule="R3", location="src/c.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "ruff":
            return (0, (r1,))
        if check.name == "mypy":
            return (0, (r2,))
        return (0, (r3,))

    findings, untrustworthy = run(runner)
    assert findings == (r1, r2, r3)
    assert untrustworthy == ()


def test_duplicate_fingerprints_deduplicated() -> None:
    """Duplicates are deduplicated; first-seen order is kept."""
    r1 = _make_record(rule="R1", location="src/a.py")
    r2 = _make_record(rule="R2", location="src/b.py")
    r_dup = _make_record(rule="R1", location="src/a.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "ruff":
            return (0, (r1, r2))
        if check.name == "mypy":
            return (0, (r_dup,))
        return _all_ok(check)

    findings, _ = run(runner)
    assert findings == (r1, r2)


def test_oserror_drops_findings() -> None:
    """OSError drops findings and records the tool name."""
    r1 = _make_record(rule="R1", location="src/a.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "mypy":
            raise OSError("No such file")
        if check.name == "ruff":
            return (0, (r1,))
        return _all_ok(check)

    findings, untrustworthy = run(runner)
    assert findings == (r1,)
    assert untrustworthy == ("mypy",)


def test_timeout_error_drops_findings() -> None:
    """TimeoutError drops findings and records the tool name."""
    r1 = _make_record(rule="R1", location="src/a.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "pytest":
            raise TimeoutError("Timed out")
        if check.name == "ruff":
            return (0, (r1,))
        return _all_ok(check)

    findings, untrustworthy = run(runner)
    assert findings == (r1,)
    assert untrustworthy == ("pytest",)


def test_bool_exit_code_is_untrustworthy() -> None:
    """A bool exit code is treated as bad."""

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return (True, ())

    findings, untrustworthy = run(runner)
    assert findings == ()
    assert "ruff" in untrustworthy


def test_float_exit_code_is_untrustworthy() -> None:
    """A float exit code is treated as bad."""

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return (1.0, ())  # type: ignore[return-value]

    findings, untrustworthy = run(runner)
    assert findings == ()
    assert "ruff" in untrustworthy


def test_negative_exit_code_is_untrustworthy() -> None:
    """A negative exit code is treated as untrustworthy."""
    r1 = _make_record(rule="R1", location="src/a.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return (-1, (r1,))

    findings, untrustworthy = run(runner)
    assert findings == ()
    assert "ruff" in untrustworthy


def test_nonzero_exit_with_findings_keeps_them() -> None:
    """A nonzero exit that yielded findings is a completed run."""
    r1 = _make_record(rule="R1", location="src/a.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return (1, (r1,))

    findings, untrustworthy = run(runner)
    assert findings == (r1,)
    assert untrustworthy == ()


def test_nonzero_exit_no_findings_is_untrustworthy() -> None:
    """Nonzero exit with no findings is untrustworthy."""

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return (1, ())

    findings, untrustworthy = run(runner)
    assert findings == ()
    assert "ruff" in untrustworthy


def test_zero_exit_no_findings_is_ok() -> None:
    """Zero exit with no findings is a valid completed run."""

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return (0, ())

    findings, untrustworthy = run(runner)
    assert findings == ()
    assert untrustworthy == ()


def test_unexpected_exception_propagated() -> None:
    """Unexpected exceptions from check_runner are propagated."""

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "mypy":
            raise ValueError("unexpected error")
        return _all_ok(check)

    with pytest.raises(ValueError, match="unexpected error"):
        run(runner)


def test_no_findings_anywhere() -> None:
    """When no checks produce findings, both outputs are empty."""

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return _all_ok(check)

    findings, untrustworthy = run(runner)
    assert findings == ()
    assert untrustworthy == ()


def test_one_missing_executable() -> None:
    """One check raises OSError, others still run."""
    r1 = _make_record(rule="R1", location="src/a.py")
    r2 = _make_record(rule="R2", location="src/b.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "vulture":
            raise OSError("No such file or directory")
        if check.name == "ruff":
            return (0, (r1,))
        if check.name == "mypy":
            return (0, (r2,))
        return _all_ok(check)

    findings, untrustworthy = run(runner)
    assert findings == (r1, r2)
    assert untrustworthy == ("vulture",)


def test_non_int_exit_from_runner() -> None:
    """A runner returning a non-int exit code marks the tool untrustworthy."""

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        return (None, ())  # type: ignore[return-value]

    findings, untrustworthy = run(runner)
    assert findings == ()
    assert "ruff" in untrustworthy


def test_order_preserved_across_checks() -> None:
    """Findings appear in first-seen order across all checks."""
    r1 = _make_record(rule="R1", location="src/a.py")
    r2 = _make_record(rule="R2", location="src/b.py")
    r3 = _make_record(rule="R3", location="src/c.py")
    r4 = _make_record(rule="R4", location="src/d.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "ruff":
            return (0, (r1, r2))
        if check.name == "mypy":
            return (0, (r3,))
        if check.name == "vulture":
            return (0, (r4,))
        return _all_ok(check)

    findings, _ = run(runner)
    assert findings == (r1, r2, r3, r4)


def test_mixed_success_failure_duplicates() -> None:
    """Mixed results: successes kept, failures dropped, duplicates removed."""
    r1 = _make_record(rule="R1", location="src/a.py")
    r2 = _make_record(rule="R2", location="src/b.py")
    r_dup = _make_record(rule="R1", location="src/a.py")

    def runner(check: scan_batch.Check) -> tuple[int, tuple[FindingRecord, ...]]:
        if check.name == "ruff":
            return (0, (r1,))
        if check.name == "mypy":
            raise OSError("missing")
        if check.name == "vulture":
            return (0, (r_dup, r2))
        return _all_ok(check)

    findings, untrustworthy = run(runner)
    assert findings == (r1, r2)
    assert untrustworthy == ("mypy",)
