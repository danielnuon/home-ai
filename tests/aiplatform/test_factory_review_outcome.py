"""Tests for review_job.outcome (spec v2 9.3, decision 259)."""

import importlib.util
import sys
from pathlib import Path

# Load review_job from the repo path
_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "review_job.py"
_SPEC = importlib.util.spec_from_file_location("review_job_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
rj = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rj
_SPEC.loader.exec_module(rj)

# Also load verdict for constructing test data
_VPATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "verdict.py"
_VSPEC = importlib.util.spec_from_file_location("verdict_under_test", _VPATH)
assert _VSPEC is not None and _VSPEC.loader is not None
vm = importlib.util.module_from_spec(_VSPEC)
_VSPEC.loader.exec_module(vm)


def _make_verdict(verdict_str, findings=None, probes=None):
    """Helper to build a verdict.Verdict dataclass."""
    if findings is None:
        findings = []
    if probes is None:
        probes = []
    return vm.Verdict(
        verdict=verdict_str,
        findings=tuple(findings),
        probes=tuple(probes),
    )


def _make_finding(file="a.py", line=1, severity="minor", why="test"):
    """Helper to build a verdict.Finding dataclass."""
    return vm.Finding(file=file, line=line, severity=severity, why=why)


class TestOutcome:
    """Tests for the outcome function."""

    def test_none_verdict_bad_json(self):
        """outcome(None, 0, "bad json", 0) -> retry_review."""
        result = rj.outcome(None, 0, "bad json", 0)
        assert result == {
            "action": "retry_review",
            "note": "verdict unreadable: bad json",
        }

    def test_approve_two_minor_findings(self):
        """Approve with 2 minor findings, 0 probe failures -> approve."""
        v = _make_verdict(
            "approve",
            findings=[
                _make_finding(severity="minor"),
                _make_finding(severity="minor"),
            ],
        )
        result = rj.outcome(v, 0, "", 0)
        assert result == {
            "action": "approve",
            "note": "approved with 2 minor findings",
        }

    def test_approve_no_findings_one_probe_failure(self):
        """approve, no findings, 1 probe failure, rounds 0 -> rework."""
        v = _make_verdict("approve", findings=[])
        result = rj.outcome(v, 1, "", 0)
        assert result == {
            "action": "rework",
            "note": "0 blocking findings, 1 probe failures",
        }

    def test_changes_blocking_finding_rounds_1(self):
        """Changes with 1 blocking finding, rounds 1 -> rework."""
        v = _make_verdict(
            "changes",
            findings=[_make_finding(severity="blocking")],
        )
        result = rj.outcome(v, 0, "", 1)
        assert result == {
            "action": "rework",
            "note": "1 blocking findings, 0 probe failures",
        }

    def test_changes_blocking_finding_rounds_2(self):
        """Changes with 1 blocking finding, rounds 2 -> park."""
        v = _make_verdict(
            "changes",
            findings=[_make_finding(severity="blocking")],
        )
        result = rj.outcome(v, 0, "", 2)
        assert result == {
            "action": "park",
            "note": "still blocked after 2 rounds",
        }

    def test_changes_only_minor_findings(self):
        """Changes with only minor findings -> rework at rounds 0."""
        v = _make_verdict(
            "changes",
            findings=[_make_finding(severity="minor")],
        )
        result = rj.outcome(v, 0, "", 0)
        assert result == {
            "action": "rework",
            "note": "0 blocking findings, 0 probe failures",
        }


def test_invalid_counts_and_verdict_fail_closed() -> None:
    """Malformed outcomes must never give the integrator an approval."""
    import pytest

    approved = _make_verdict("approve")
    for args in [
        (approved, -1, 0),
        (approved, 0, -1),
        (approved, False, 0),
        (approved, 0, True),
        (_make_verdict("unknown"), 0, 0),
        (_make_verdict("approve", [_make_finding(severity="x")]), 0, 0),
    ]:
        with pytest.raises(ValueError):
            rj.outcome(args[0], args[1], "", args[2])


def test_blocking_finding_or_failure_always_wins() -> None:
    """Agree with verdict.blocks even for contradictory approval data."""
    from itertools import product

    for label, count, probes, rounds in product(
        ("approve", "changes"), (0, 2), (0, 1), (0, 1, 2, 3)
    ):
        verdict = _make_verdict(label, [_make_finding(severity="blocking")] * count)
        action = "rework" if rounds < 2 else "park"
        expected = action if vm.blocks(verdict, probes) else "approve"
        result = rj.outcome(verdict, probes, "", rounds)
        assert result["action"] == expected
        if expected == "rework":
            assert result["note"] == f"{count} blocking findings, {probes} probe failures"
