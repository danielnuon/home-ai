"""Report the result of ten planner replays."""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import replay_report


def _make_case(past: str, reference_first_pass: bool) -> dict[str, Any]:
    """A replay case with past id and reference_first_pass flag."""
    return {"past": past, "reference_first_pass": reference_first_pass}


def _make_outcome(
    plan_valid: bool = True,
    first_try: bool = True,
    passed: int = 4,
    ended: int = 4,
) -> replay_report.Outcome:
    """An Outcome with the given fields."""
    return replay_report.Outcome(plan_valid, first_try, passed, ended)


def _make_cases() -> list[dict[str, Any]]:
    """Ten cases with past "old-0" to "old-9" and reference_first_pass True."""
    return [_make_case(f"old-{i}", True) for i in range(10)]


class TestReportNotFinished:
    """Tests for the not-finished case."""

    def test_one_none_outcome(self) -> None:
        """One None outcome gives code 2 and "Not finished: 1 of 10"."""
        cases = _make_cases()
        found: dict[str, replay_report.Outcome | None] = {}
        for i in range(10):
            cid = f"old-{i}"
            if i == 0:
                found[cid] = None
            else:
                found[cid] = _make_outcome()
        text, code = replay_report.report(cases, found)
        assert code == 2
        assert text == "Not finished: 1 of 10 items have ended."
        assert "passed" not in text

    def test_one_missing_outcome(self) -> None:
        """One missing outcome gives code 2 and "Not finished: 1 of 10"."""
        cases = _make_cases()
        found: dict[str, replay_report.Outcome | None] = {}
        for i in range(10):
            cid = f"old-{i}"
            if i == 0:
                pass  # missing
            else:
                found[cid] = _make_outcome()
        text, code = replay_report.report(cases, found)
        assert code == 2
        assert text == "Not finished: 1 of 10 items have ended."
        assert "passed" not in text

    def test_one_none_and_one_missing(self) -> None:
        """One None and one missing gives code 2 and "Not finished: 2 of 10"."""
        cases = _make_cases()
        found: dict[str, replay_report.Outcome | None] = {}
        for i in range(10):
            cid = f"old-{i}"
            if i == 0:
                found[cid] = None
            elif i == 1:
                pass  # missing
            else:
                found[cid] = _make_outcome()
        text, code = replay_report.report(cases, found)
        assert code == 2
        assert text == "Not finished: 2 of 10 items have ended."
        assert "passed" not in text


class TestReportSuccess:
    """Tests for successful report results."""

    def test_eight_first_try(self) -> None:
        """Eight at first try gives code 0."""
        cases = _make_cases()
        found: dict[str, replay_report.Outcome | None] = {}
        for i in range(10):
            cid = f"old-{i}"
            if i < 8:
                found[cid] = _make_outcome(first_try=True, passed=4, ended=4)
            else:
                found[cid] = _make_outcome(first_try=False, passed=3, ended=4)
        _, code = replay_report.report(cases, found)
        assert code == 0

    def test_seven_first_try(self) -> None:
        """Seven at first try gives code 1."""
        cases = _make_cases()
        found: dict[str, replay_report.Outcome | None] = {}
        for i in range(10):
            cid = f"old-{i}"
            if i < 7:
                found[cid] = _make_outcome(first_try=True, passed=4, ended=4)
            else:
                found[cid] = _make_outcome(first_try=False, passed=3, ended=4)
        _, code = replay_report.report(cases, found)
        assert code == 1

    def test_ten_first_try_one_invalid(self) -> None:
        """Ten at first try but one plan invalid gives code 1."""
        cases = _make_cases()
        found: dict[str, replay_report.Outcome | None] = {}
        for i in range(10):
            cid = f"old-{i}"
            if i == 0:
                found[cid] = _make_outcome(plan_valid=False, first_try=True, passed=4, ended=4)
            else:
                found[cid] = _make_outcome(plan_valid=True, first_try=True, passed=4, ended=4)
        _, code = replay_report.report(cases, found)
        assert code == 1


class TestReportMixedResult:
    """Tests for a mixed result with all three case line types."""

    def test_exact_text(self) -> None:
        """Exact text of one mixed result with the three kinds of case line."""
        cases = _make_cases()
        found: dict[str, replay_report.Outcome | None] = {}
        # 0: plan invalid, first try
        found["old-0"] = _make_outcome(plan_valid=False, first_try=True, passed=4, ended=4)
        # 1: valid plan, first try
        found["old-1"] = _make_outcome(plan_valid=True, first_try=True, passed=4, ended=4)
        # 2: valid plan, not first try
        found["old-2"] = _make_outcome(plan_valid=True, first_try=False, passed=3, ended=4)
        # 3-9: valid plan, first try
        for i in range(3, 10):
            found[f"old-{i}"] = _make_outcome(plan_valid=True, first_try=True, passed=4, ended=4)

        text, code = replay_report.report(cases, found)

        expected_lines = [
            "Not passed.",
            "Valid plans: 9 of 10.",
            "Passed at the first try: 8 items; the old specs: 10. The bar is 80%: 8 items.",
            "Both sides count checks passed at attempt 1; faults found in review count on neither.",
            "Tasks that passed at the first try: 39 of 40.",
            "replay-bills: first try",
            "old-0: no valid plan",
            "old-1: first try",
            "old-2: needed more tries or got stuck",
            "old-3: first try",
            "old-4: first try",
            "old-5: first try",
            "old-6: first try",
            "old-7: first try",
            "old-8: first try",
            "old-9: first try",
        ]
        expected = "\n".join(expected_lines)
        assert text == expected
        assert code == 1
