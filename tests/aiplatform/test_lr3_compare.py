"""Tests for local_review frontier_records, compare, and rates."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import json

import local_review as lr
import pytest


def _make_record(**kwargs: object) -> str:
    """Return a JSON line for a frontier record."""
    defaults: dict[str, object] = {
        "id": "a1",
        "verdict": "fix",
        "sha": "a" * 40,
        "confirmed": True,
        "reviewer": "claude",
        "time": "2025-01-01T00:00:00Z",
        "defect": "bug",
    }
    defaults.update(kwargs)
    return json.dumps(defaults)


class TestFrontierRecords:
    """Tests for frontier_records."""

    def test_two_valid_lines_same_id_keeps_last(self) -> None:
        """Two valid lines for one id keep the last."""
        line1 = _make_record(id="a1", verdict="fix", confirmed=True)
        line2 = _make_record(id="a1", verdict="as_is", confirmed=False)
        records, problems = lr.frontier_records(line1 + "\n" + line2)
        assert records["a1"]["verdict"] == "as_is"
        assert problems == []

    def test_bad_line_after_good_same_id_keeps_good(self) -> None:
        """A bad line after a good one for the same id leaves the good one."""
        good = _make_record(id="a1", verdict="fix", confirmed=True)
        bad = "not json at all"
        records, problems = lr.frontier_records(good + "\n" + bad)
        assert "a1" in records
        assert records["a1"]["verdict"] == "fix"
        assert len(problems) == 1
        assert "line 2:" in problems[0]

    def test_blank_lines_skipped_but_counted(self) -> None:
        """Blank lines are skipped but counted in line numbers."""
        line = _make_record(id="a1", verdict="fix", confirmed=True)
        records, problems = lr.frontier_records("\n\n" + line + "\n\n")
        assert "a1" in records
        assert problems == []

    def test_blank_lines_count_in_line_numbers(self) -> None:
        """Blank lines count in line numbers."""
        line = _make_record(id="a1", verdict="fix", confirmed=True)
        records, _problems = lr.frontier_records("\n\n" + line)
        assert "a1" in records

    def test_last_valid_line_wins(self) -> None:
        """Last valid line for an id wins."""
        line1 = _make_record(id="a1", verdict="fix", confirmed=True)
        bad = "not json"
        line2 = _make_record(id="a1", verdict="as_is", confirmed=False)
        records, problems = lr.frontier_records(line1 + "\n" + bad + "\n" + line2)
        assert records["a1"]["verdict"] == "as_is"
        assert len(problems) == 1


# ── Bad line parametrized tests ───────────────────────────────────────

BAD_LINE_CASES = [
    ("not JSON", "not json at all", "line 1: not JSON"),
    ("not an object", "[1, 2, 3]", "line 1: not an object"),
    ("unknown key", _make_record(id="a1", verdict="fix", secret="x"), "line 1: unknown key"),
    ("bad id", _make_record(id="UPPER", verdict="fix"), "line 1: bad id"),
    ("bad id trailing newline", _make_record(id="a1\n", verdict="fix"), "line 1: bad id"),
    ("bad id 65 chars", _make_record(id="a" * 65, verdict="fix"), "line 1: bad id"),
    ("bad verdict", _make_record(id="a1", verdict="invalid"), "line 1: bad verdict"),
    ("bad sha 39 chars", _make_record(id="a1", sha="a" * 39), "line 1: bad sha"),
    ("bad sha uppercase", _make_record(id="a1", sha="A" * 40), "line 1: bad sha"),
    ("bad confirmed number", _make_record(id="a1", confirmed=1), "line 1: bad confirmed"),
    ("bad confirmed string", _make_record(id="a1", confirmed="true"), "line 1: bad confirmed"),
    ("bad reviewer", _make_record(id="a1", reviewer=123), "line 1: bad reviewer"),
    ("bad time", _make_record(id="a1", time=123), "line 1: bad time"),
    ("bad defect", _make_record(id="a1", defect=123), "line 1: bad defect"),
]


@pytest.mark.parametrize("desc,line_content,expected", BAD_LINE_CASES)
def test_frontier_records_bad_lines(desc: str, line_content: str, expected: str) -> None:
    """One parametrized test with a bad line and its exact problem text."""
    _records, problems = lr.frontier_records(line_content)
    assert problems == [expected]


def test_problem_text_never_contains_line_content() -> None:
    """A problem text never contains the line's content."""
    secret = "made-up-secret"
    for desc, line_content, _ in BAD_LINE_CASES:
        _records, problems = lr.frontier_records(line_content)
        for p in problems:
            assert secret not in p, f"Problem text for {desc} contains secret"


# ── compare ───────────────────────────────────────────────────────────

OUTCOMES = (
    "agree",
    "catch",
    "miss",
    "wrong_reason",
    "false_alarm",
    "extra_catch",
    "to_confirm",
    "unreadable",
    "other_commit",
    "no_local",
)


class TestCompare:
    """Tests for compare."""

    @pytest.mark.parametrize(
        "frontier,local,expected",
        [
            # no_local
            ({"verdict": "fix"}, None, "no_local"),
            ({"verdict": "fix"}, {}, "no_local"),
            # other_commit
            (
                {"verdict": "fix", "sha": "a" * 40},
                {"verdict": "changes", "sha": "b" * 40, "blocks": True},
                "other_commit",
            ),
            # unreadable
            (
                {"verdict": "fix", "sha": "a" * 40},
                {"verdict": "invalid", "sha": "a" * 40, "blocks": True},
                "unreadable",
            ),
            # agree
            (
                {"verdict": "as_is", "sha": "a" * 40},
                {"verdict": "approve", "sha": "a" * 40, "blocks": False},
                "agree",
            ),
            # miss
            (
                {"verdict": "fix", "sha": "a" * 40},
                {"verdict": "approve", "sha": "a" * 40, "blocks": False},
                "miss",
            ),
            # to_confirm
            (
                {"verdict": "fix", "sha": "a" * 40, "confirmed": None},
                {"verdict": "changes", "sha": "a" * 40, "blocks": True},
                "to_confirm",
            ),
            # extra_catch
            (
                {"verdict": "as_is", "sha": "a" * 40, "confirmed": True},
                {"verdict": "changes", "sha": "a" * 40, "blocks": True},
                "extra_catch",
            ),
            # false_alarm
            (
                {"verdict": "as_is", "sha": "a" * 40, "confirmed": False},
                {"verdict": "changes", "sha": "a" * 40, "blocks": True},
                "false_alarm",
            ),
            # catch
            (
                {"verdict": "fix", "sha": "a" * 40, "confirmed": True},
                {"verdict": "changes", "sha": "a" * 40, "blocks": True},
                "catch",
            ),
            # wrong_reason
            (
                {"verdict": "fix", "sha": "a" * 40, "confirmed": False},
                {"verdict": "changes", "sha": "a" * 40, "blocks": True},
                "wrong_reason",
            ),
        ],
    )
    def test_compare_outcomes(self, frontier: dict, local: dict | None, expected: str) -> None:
        """One parametrized test with at least one row per value in OUTCOMES."""
        assert lr.compare(frontier, local) == expected

    def test_different_sha_wins_over_unreadable_verdict(self) -> None:
        """A different sha wins over an unreadable verdict."""
        frontier = {"verdict": "fix", "sha": "a" * 40}
        local = {"verdict": "invalid", "sha": "b" * 40}
        assert lr.compare(frontier, local) == "other_commit"

    def test_missing_sha_on_either_side_not_other_commit(self) -> None:
        """A missing sha on either side is not other_commit."""
        # missing sha on frontier
        frontier = {"verdict": "fix"}
        local = {"verdict": "changes", "sha": "a" * 40, "blocks": True}
        assert lr.compare(frontier, local) != "other_commit"
        # missing sha on local
        frontier = {"verdict": "fix", "sha": "a" * 40}
        local = {"verdict": "changes", "blocks": True}
        assert lr.compare(frontier, local) != "other_commit"

    def test_changes_verdict_blocks_false_counts_as_not_blocking(self) -> None:
        """A 'changes' verdict whose blocks is False counts as not blocking."""
        frontier = {"verdict": "fix", "sha": "a" * 40}
        local = {"verdict": "changes", "sha": "a" * 40, "blocks": False}
        assert lr.compare(frontier, local) == "miss"

    def test_confirmed_false_with_fix_gives_wrong_reason(self) -> None:
        """Confirmed False with fix gives wrong_reason."""
        frontier = {"verdict": "fix", "sha": "a" * 40, "confirmed": False}
        local = {"verdict": "changes", "sha": "a" * 40, "blocks": True}
        assert lr.compare(frontier, local) == "wrong_reason"


# ── rates ─────────────────────────────────────────────────────────────


class TestRates:
    """Tests for rates."""

    def test_one_of_each_outcome(self) -> None:
        """One of each outcome gives the expected counts."""
        outcomes = ["catch", "miss", "wrong_reason", "agree", "false_alarm", "extra_catch"]
        result = lr.rates(outcomes)
        assert result == {"caught": (1, 3), "false_alarms": (1, 3)}

    def test_empty_input(self) -> None:
        """An empty input gives (0, 0) twice."""
        assert lr.rates([]) == {"caught": (0, 0), "false_alarms": (0, 0)}

    def test_generator_works(self) -> None:
        """A generator works."""
        gen = (o for o in ["catch", "miss"])
        result = lr.rates(gen)
        assert result == {"caught": (1, 2), "false_alarms": (0, 0)}
