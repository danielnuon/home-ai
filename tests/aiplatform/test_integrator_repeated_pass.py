"""Tests for the integrator's repeated-pass guard (task already merged)."""

import copy
import importlib.util
import sys
from datetime import date
from pathlib import Path
from typing import Any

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
        self.merged_commit_calls: list[tuple[int, str, str]] = []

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

    def merged_commit(self, number: int, branch: str, sha: str) -> str | None:
        """Return None to its FakeGitHub."""
        self.merged_commit_calls.append((number, branch, sha))
        return None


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


def test_identical_task_after_successful_merge() -> None:
    """Test: identical task re-passed after a successful merge is held."""
    gh = FakeGitHub()
    task = _make_task(risk="R0")
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    # First pass: successful merge
    result1 = ig.step(
        task,
        gh,
        ledger,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=True,
    )
    assert result1.action == "merge"
    assert gh.merge_calls == [(1, "a" * 40)]
    assert len(ledger["merges"]) == 1

    # Save ledger state before second pass
    ledger_before = copy.deepcopy(ledger)
    gh_before_calls = copy.deepcopy(gh.open_pr_calls)

    # Second pass: same task id already in merges
    result2 = ig.step(
        task,
        gh,
        ledger,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=True,
    )
    assert result2.action == "hold"
    assert result2.reason == "task already merged"

    # No client calls on the repeat
    assert gh.open_pr_calls == gh_before_calls
    assert gh.merge_calls == [(1, "a" * 40)]

    # Ledger unchanged on repeat
    assert ledger == ledger_before


def test_unrelated_item_in_merges() -> None:
    """Test: an unrelated item in merges does not block the current task."""
    gh = FakeGitHub()
    task = _make_task(task_id="t2", branch="local/t2")
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]
    # Add a merge record for a different task
    ledger["merges"].append(
        {
            "sha": "c" * 40,
            "item": "t1",
            "risk": "R0",
            "owner_tapped": False,
            "reverted": False,
            "escape": False,
            "date": TODAY.isoformat(),
        }
    )

    result = ig.step(
        task,
        gh,
        ledger,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=True,
    )
    assert result.action == "merge"
    assert gh.merge_calls == [(1, "a" * 40)]


def test_pr_only_record_no_merge() -> None:
    """Test: a PR-only record (task.id in prs but not in merges) does not block."""
    gh = FakeGitHub()
    task = _make_task(task_id="t3", branch="local/t3")
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]
    # Record a PR but no merge
    ledger["prs"]["t3"] = 5

    result = ig.step(
        task,
        gh,
        ledger,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=True,
    )
    assert result.action == "merge"
    assert gh.merge_calls == [(1, "a" * 40)]


def test_reverted_record_blocks_new_id() -> None:
    """Test: a reverted merge record blocks the same task id (requires new review)."""
    gh = FakeGitHub()
    task = _make_task(task_id="t4", branch="local/t4")
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]
    # Add a reverted merge record for the same task id
    ledger["merges"].append(
        {
            "sha": "d" * 40,
            "item": "t4",
            "risk": "R0",
            "owner_tapped": False,
            "reverted": True,
            "escape": False,
            "date": TODAY.isoformat(),
        }
    )

    result = ig.step(
        task,
        gh,
        ledger,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=True,
    )
    assert result.action == "hold"
    assert result.reason == "task already merged"
    assert gh.open_pr_calls == []
