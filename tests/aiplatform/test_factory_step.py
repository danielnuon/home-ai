"""Tests for the integrator's step function (spec v2 9.3, decision 259)."""

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

_LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_LOCAL_CODER))

_PATH = _LOCAL_CODER / "integrator.py"
_SPEC = importlib.util.spec_from_file_location("integrator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ig = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ig
_SPEC.loader.exec_module(ig)

from integrator import Task  # noqa: E402


class FakeGitHub:
    """A fake GitHub object for step tests."""

    def __init__(
        self,
        pr_head_val: str | None = None,
        pr_files_val: list[str] | None = None,
        check_state_val: str = "success",
        merge_val: str | None = None,
    ) -> None:
        """Initialize the fake GitHub client.

        Args:
            pr_head_val: The value to return from pr_head.
            pr_files_val: The value to return from pr_files.
            check_state_val: The value to return from check_state.
            merge_val: The value to return from merge.
        """
        self.pr_head_val = pr_head_val
        self.pr_files_val = pr_files_val or []
        self.check_state_val = check_state_val
        self.merge_val = merge_val or "b" * 40
        self.open_pr_calls: list[tuple[str, str, str]] = []
        self.pr_files_calls: list[int] = []
        self.check_state_calls: list[str] = []
        self.merge_calls: list[tuple[int, str]] = []

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Open a PR and return its number."""
        self.open_pr_calls.append((head, title, body))
        return 1

    def pr_head(self, number: int) -> str:
        """Return the PR head commit."""
        return self.pr_head_val or "a" * 40

    def pr_files(self, number: int) -> list[str]:
        """Return the PR files."""
        self.pr_files_calls.append(number)
        return self.pr_files_val

    def check_state(self, sha: str, name: str = "ci") -> str:
        """Return the CI check state for the given sha."""
        self.check_state_calls.append(sha)
        return self.check_state_val

    def merge(self, number: int, sha: str) -> str:
        """Merge the PR and return the merge sha."""
        self.merge_calls.append((number, sha))
        return self.merge_val


TODAY = date(2026, 12, 19)
SEED = [True] * 10


def _empty_ledger() -> dict[str, Any]:
    return {"version": 1, "merges": [], "seeded": [], "prs": {}}


def _make_task(
    risk: str = "R0",
    sha: str = "a" * 40,
    branch: str = "local/t1",
    task_id: str = "t1",
) -> Task:
    return Task(id=task_id, title="T", branch=branch, sha=sha, risk=risk)


def test_head_moved() -> None:
    """Test 1: Head moved (pr_head returns "b"*40): Decision("hold", "branch changed after review").

    no merge call, PR recorded in ledger["prs"].
    """
    gh = FakeGitHub(pr_head_val="b" * 40)
    task = _make_task()
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    result = ig.step(
        task, gh, ledger, patterns=["scripts/local-coder/integrator.py"], today=TODAY, allow_r1=True
    )

    assert result.action == "hold"
    assert result.reason == "branch changed after review"
    assert gh.merge_calls == []
    assert ledger["prs"]["t1"] == 1


def test_ci_pending() -> None:
    """Test 2: CI pending: ("hold", "waiting for ci"), no merge."""
    gh = FakeGitHub(check_state_val="pending")
    task = _make_task()
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    result = ig.step(
        task, gh, ledger, patterns=["scripts/local-coder/integrator.py"], today=TODAY, allow_r1=True
    )

    assert result.action == "hold"
    assert result.reason == "waiting for ci"
    assert gh.merge_calls == []


def test_protected_file() -> None:
    """Test 3: A protected file in the PR: ("park", ...), no merge, even with risk R0."""
    gh = FakeGitHub(pr_files_val=["scripts/local-coder/integrator.py"])
    task = _make_task(risk="R0")
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    result = ig.step(
        task, gh, ledger, patterns=["scripts/local-coder/integrator.py"], today=TODAY, allow_r1=True
    )

    assert result.action == "park"
    assert gh.merge_calls == []


def test_all_good_r0() -> None:
    """Test 4: All good, R0: merge called once with (n, "a"*40); one merge record appended.

    with the merge sha, item == "t1", owner_tapped False, date == "2026-12-19".
    """
    gh = FakeGitHub()
    task = _make_task(risk="R0")
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    result = ig.step(
        task, gh, ledger, patterns=["scripts/local-coder/integrator.py"], today=TODAY, allow_r1=True
    )

    assert result.action == "merge"
    assert result.reason == "all checks passed"
    assert gh.merge_calls == [(1, "a" * 40)]
    assert len(ledger["merges"]) == 1
    mr = ledger["merges"][0]
    assert mr["sha"] == gh.merge_val
    assert mr["item"] == "t1"
    assert mr["owner_tapped"] is False
    assert mr["date"] == "2026-12-19"


def test_r1_allow_r1_false() -> None:
    """Test 5: R1 with allow_r1=False: ("wait_owner", "R1 auto-merge is off"), no merge."""
    gh = FakeGitHub()
    task = _make_task(risk="R1")
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    result = ig.step(
        task,
        gh,
        ledger,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=False,
    )

    assert result.action == "wait_owner"
    assert result.reason == "R1 auto-merge is off"
    assert gh.merge_calls == []


def test_daily_cap_reached() -> None:
    """Test 6: Ten merges dated today already in the ledger: ("hold", "daily merge cap reached").

    ten dated yesterday: merges.
    """
    yesterday = TODAY - timedelta(days=1)

    # Ten merges today -> cap reached
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]
    for i in range(10):
        ledger["merges"].append(
            {
                "sha": "c" * 40,
                "item": f"old{i}",
                "risk": "R0",
                "owner_tapped": False,
                "reverted": False,
                "escape": False,
                "date": TODAY.isoformat(),
            }
        )

    gh = FakeGitHub()
    task = _make_task(risk="R0")

    result = ig.step(
        task, gh, ledger, patterns=["scripts/local-coder/integrator.py"], today=TODAY, allow_r1=True
    )

    assert result.action == "hold"
    assert result.reason == "daily merge cap reached"
    assert gh.merge_calls == []

    # Ten merges yesterday -> should merge
    ledger2 = _empty_ledger()
    ledger2["seeded"] = SEED[:]
    for i in range(10):
        ledger2["merges"].append(
            {
                "sha": "c" * 40,
                "item": f"old{i}",
                "risk": "R0",
                "owner_tapped": False,
                "reverted": False,
                "escape": False,
                "date": yesterday.isoformat(),
            }
        )

    gh2 = FakeGitHub()
    task2 = _make_task(risk="R0")

    result2 = ig.step(
        task2,
        gh2,
        ledger2,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=True,
    )

    assert result2.action == "merge"
    assert gh2.merge_calls == [(1, "a" * 40)]


def test_unknown_risk() -> None:
    """Test 7: Risk "R9" raises ValueError."""
    gh = FakeGitHub()
    task = _make_task(risk="R9")
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    with pytest.raises(ValueError):
        ig.step(
            task,
            gh,
            ledger,
            patterns=["scripts/local-coder/integrator.py"],
            today=TODAY,
            allow_r1=True,
        )


def test_brake_on_r1() -> None:
    """Test 8: Seeded results [True]*5 (brake on) with R1 and allow_r1=True.

    ("wait_owner", "quality brake is on").
    """
    gh = FakeGitHub()
    task = _make_task(risk="R1")
    ledger = _empty_ledger()
    ledger["seeded"] = [True] * 5  # fewer than SEEDED_MIN_SAMPLES (10)

    result = ig.step(
        task, gh, ledger, patterns=["scripts/local-coder/integrator.py"], today=TODAY, allow_r1=True
    )

    assert result.action == "wait_owner"
    assert result.reason == "quality brake is on"
    assert gh.merge_calls == []
