"""Tests for the lost-merge-reply fix (ig41)."""

import importlib.util
import sys
from datetime import date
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
    """A small fake GitHub for ig41 tests."""

    def __init__(
        self,
        merged_commit_val: str | None = None,
        raise_merged_commit: bool = False,
    ) -> None:
        """Initialize the fake GitHub client."""
        self.merged_commit_val = merged_commit_val
        self.raise_merged_commit = raise_merged_commit
        self.merged_commit_calls: list[tuple[int, str, str]] = []
        self.open_pr_calls: list[tuple[str, str, str]] = []
        self.pr_head_calls: list[int] = []
        self.pr_files_calls: list[int] = []
        self.check_state_calls: list[str] = []
        self.merge_calls: list[tuple[int, str]] = []

    def merged_commit(self, number: int, branch: str, sha: str) -> str | None:
        """Return the merged commit or None."""
        self.merged_commit_calls.append((number, branch, sha))
        if self.raise_merged_commit:
            from github_client import GitHubError

            raise GitHubError(500, "boom")
        return self.merged_commit_val

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Open a PR and return its number."""
        self.open_pr_calls.append((head, title, body))
        return 1

    def pr_head(self, number: int) -> str:
        """Return the PR head commit."""
        self.pr_head_calls.append(number)
        return "a" * 40

    def pr_files(self, number: int) -> list[str]:
        """Return the PR files."""
        self.pr_files_calls.append(number)
        return []

    def check_state(self, sha: str, name: str = "ci") -> str:
        """Return the CI check state."""
        self.check_state_calls.append(sha)
        return "success"

    def merge(self, number: int, sha: str) -> str:
        """Merge the PR and return the merge sha."""
        self.merge_calls.append((number, sha))
        return "b" * 40


TODAY = date(2026, 12, 19)
PATTERNS = ["config/"]


def _empty_ledger() -> dict[str, Any]:
    return {"version": 1, "merges": [], "seeded": [], "prs": {}}


def _make_task(
    task_id: str = "t1",
    branch: str = "local/t1",
    sha: str = "a" * 40,
    risk: str = "R0",
) -> Task:
    return Task(id=task_id, title="T", branch=branch, sha=sha, risk=risk)


def test_pr_recorded_merged_commit_returns_sha() -> None:
    """Test: prs t1 = 5 and merged_commit returns 'b'*40: hold with reason, one merge record."""
    gh = FakeGitHub(merged_commit_val="b" * 40)
    task = _make_task()
    ledger = _empty_ledger()
    ledger["prs"]["t1"] = 5

    result = ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "hold"
    assert result.reason == "task already merged"
    assert len(ledger["merges"]) == 1
    expected = {
        "sha": "b" * 40,
        "item": "t1",
        "risk": "R0",
        "owner_tapped": False,
        "reverted": False,
        "escape": False,
        "date": TODAY.isoformat(),
    }
    assert ledger["merges"][0] == expected
    assert gh.merged_commit_calls == [(5, "local/t1", "a" * 40)]
    assert gh.open_pr_calls == []
    assert gh.merge_calls == []


def test_step_again_no_second_record() -> None:
    """Test: Running step again with the same ledger adds no second record and makes no call."""
    gh = FakeGitHub(merged_commit_val="b" * 40)
    task = _make_task()
    ledger = _empty_ledger()
    ledger["prs"]["t1"] = 5

    # First call
    ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    # Second call with same ledger
    gh2 = FakeGitHub(merged_commit_val="b" * 40)
    result = ig.step(task, gh2, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "hold"
    assert result.reason == "task already merged"
    assert len(ledger["merges"]) == 1
    assert gh2.merged_commit_calls == []
    assert gh2.open_pr_calls == []
    assert gh2.merge_calls == []


def test_pr_recorded_merged_commit_returns_none() -> None:
    """Test: prs t1 = 5 and merged_commit returns None: open_pr is called and task merges."""
    gh = FakeGitHub(merged_commit_val=None)
    task = _make_task()
    ledger = _empty_ledger()
    ledger["prs"]["t1"] = 5

    result = ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "merge"
    expected_body = (
        "Factory task t1, risk R0.\nReviewed head: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa."
    )
    assert gh.open_pr_calls == [("local/t1", "Factory t1", expected_body)]
    assert gh.merge_calls == [(1, "a" * 40)]
    assert len(ledger["merges"]) == 1


def test_no_recorded_pr_merged_commit_never_called() -> None:
    """Test: No recorded PR: merged_commit is never called."""
    gh = FakeGitHub(merged_commit_val="b" * 40)
    task = _make_task()
    ledger = _empty_ledger()

    result = ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "merge"
    assert gh.merged_commit_calls == []
    expected_body = (
        "Factory task t1, risk R0.\nReviewed head: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa."
    )
    assert gh.open_pr_calls == [("local/t1", "Factory t1", expected_body)]


def test_merged_commit_raises_github_error() -> None:
    """Test: merged_commit raises GitHubError: passes through, ledger unchanged."""
    gh = FakeGitHub(raise_merged_commit=True)
    task = _make_task()
    ledger = _empty_ledger()
    ledger["prs"]["t1"] = 5

    from github_client import GitHubError

    with pytest.raises(GitHubError):
        ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert gh.open_pr_calls == []
    assert len(ledger["merges"]) == 0


def test_ten_recovered_records_eleventh_holds() -> None:
    """Test: Ten recovered records today make eleventh R0 task hold with daily cap."""
    gh = FakeGitHub(merged_commit_val=None)
    task = _make_task()
    ledger = _empty_ledger()

    # Add ten merges dated today
    for i in range(10):
        ledger["merges"].append(
            {
                "sha": "c" * 40,
                "item": f"recovered{i}",
                "risk": "R0",
                "owner_tapped": False,
                "reverted": False,
                "escape": False,
                "date": TODAY.isoformat(),
            }
        )

    result = ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "hold"
    assert result.reason == "daily merge cap reached"
    assert gh.merge_calls == []
