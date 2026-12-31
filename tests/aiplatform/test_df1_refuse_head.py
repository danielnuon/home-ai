"""Tests that a failed or changed R0 head cannot reach merge."""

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
    """A small fake GitHub for df1 tests."""

    def __init__(
        self,
        pr_head_val: str | None = None,
        pr_files_val: list[str] | None = None,
        check_state_val: str = "success",
    ) -> None:
        """Initialize the fake GitHub client."""
        self.pr_head_val = pr_head_val or "a" * 40
        self.pr_files_val = pr_files_val or []
        self.check_state_val = check_state_val
        self.open_pr_calls: list[tuple[str, str, str]] = []
        self.pr_head_calls: list[int] = []
        self.pr_files_calls: list[int] = []
        self.check_state_calls: list[str] = []
        self.merge_calls: list[tuple[int, str]] = []

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Open a PR and return its number."""
        self.open_pr_calls.append((head, title, body))
        return 1

    def pr_head(self, number: int) -> str:
        """Return the PR head commit."""
        self.pr_head_calls.append(number)
        return self.pr_head_val

    def pr_files(self, number: int) -> list[str]:
        """Return the PR files."""
        self.pr_files_calls.append(number)
        return self.pr_files_val

    def check_state(self, sha: str, name: str = "ci") -> str:
        """Return the CI check state."""
        self.check_state_calls.append(sha)
        return self.check_state_val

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


def test_head_changed_after_review_holds() -> None:
    """Test: pr_head differs from task.sha returns hold, no merge."""
    gh = FakeGitHub(pr_head_val="b" * 40)
    task = _make_task()
    ledger = _empty_ledger()

    result = ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "hold"
    assert result.reason == "branch changed after review"
    assert gh.merge_calls == []
    assert len(ledger["merges"]) == 0


def test_failed_ci_check_holds() -> None:
    """Test: ci check failed returns hold, no merge."""
    gh = FakeGitHub(check_state_val="failure")
    task = _make_task()
    ledger = _empty_ledger()

    result = ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "hold"
    assert result.reason == "waiting for ci"
    assert gh.merge_calls == []
    assert len(ledger["merges"]) == 0


def test_protected_path_file_holds() -> None:
    """Test: file in protected path returns park, no merge."""
    gh = FakeGitHub(pr_files_val=["config/settings.yaml"])
    task = _make_task()
    ledger = _empty_ledger()

    result = ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "park"
    assert result.reason == "protected path: needs an independent review"
    assert gh.merge_calls == []
    assert len(ledger["merges"]) == 0


def test_good_head_good_file_green_ci_merges() -> None:
    """Test: good head, no protected files, green ci allows merge."""
    sha = "a" * 40
    gh = FakeGitHub(pr_head_val=sha, pr_files_val=[], check_state_val="success")
    task = _make_task(sha=sha)
    ledger = _empty_ledger()

    result = ig.step(task, gh, ledger, patterns=PATTERNS, today=TODAY, allow_r1=True)

    assert result.action == "merge"
    assert result.reason == "all checks passed"
    assert len(gh.merge_calls) == 1
    assert gh.merge_calls[0] == (1, sha)
    assert len(ledger["merges"]) == 1
    assert ledger["merges"][0]["sha"] == "b" * 40
    assert ledger["merges"][0]["item"] == "t1"
    assert ledger["merges"][0]["risk"] == "R0"
    assert ledger["merges"][0]["owner_tapped"] is False
    assert ledger["merges"][0]["reverted"] is False
    assert ledger["merges"][0]["escape"] is False
    assert ledger["merges"][0]["date"] == TODAY.isoformat()
