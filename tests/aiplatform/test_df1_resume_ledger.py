"""Tests for a saved-and-reloaded ledger after an interrupted merge (df1it)."""

import importlib.util
import json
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

from integrator import Task, save_ledger  # noqa: E402


class FakeGitHub:
    """A small fake GitHub for df1it resume-ledger tests."""

    def __init__(
        self,
        merged_commit_val: str | None = None,
        raise_merge: bool = False,
    ) -> None:
        """Initialize the fake GitHub client."""
        self.merged_commit_val = merged_commit_val
        self.raise_merge = raise_merge
        self.merged_commit_calls: list[tuple[int, str, str]] = []
        self.open_pr_calls: list[tuple[str, str, str]] = []
        self.pr_head_calls: list[int] = []
        self.pr_files_calls: list[int] = []
        self.check_state_calls: list[str] = []
        self.merge_calls: list[tuple[int, str]] = []

    def merged_commit(self, number: int, branch: str, sha: str) -> str | None:
        """Return the merged commit or None."""
        self.merged_commit_calls.append((number, branch, sha))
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
        if self.raise_merge:
            raise OSError("simulated merge failure")
        return "b" * 40


TODAY = date(2026, 12, 19)
PATTERNS: list[str] = ["config/"]


def _empty_ledger() -> dict[str, Any]:
    return {"version": 1, "merges": [], "seeded": [], "prs": {}}


def _make_task(
    task_id: str = "t1",
    branch: str = "local/t1",
    sha: str = "a" * 40,
    risk: str = "R0",
    title: str = "fix internal routing bug",
) -> Task:
    return Task(id=task_id, title=title, branch=branch, sha=sha, risk=risk)


def test_merge_fails_after_open_pr_ledger_persists_and_resumes(
    tmp_path: Path,
) -> None:
    """Test: first merge raises OSError after open_pr; ledger saved and loaded resumes."""
    gh = FakeGitHub(raise_merge=True)
    task = _make_task()
    ledger = _empty_ledger()

    with pytest.raises(OSError):
        ig.step(task, gh, ledger, PATTERNS, TODAY, True)

    # open_pr was called and PR number recorded
    assert gh.open_pr_calls == [
        (
            "local/t1",
            "Factory t1",
            "Factory task t1, risk R0.\nReviewed head: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.",
        )
    ]
    assert gh.merge_calls == [(1, "a" * 40)]
    assert ledger["prs"]["t1"] == 1
    assert len(ledger["merges"]) == 0

    # Persist ledger to disk and reload
    ledger_path = str(tmp_path / "ledger.json")
    save_ledger(ledger_path, ledger)

    loaded = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    assert loaded["version"] == 1
    assert loaded["prs"]["t1"] == 1
    assert loaded["merges"] == []

    # Now resume: merged_commit returns a valid SHA
    gh2 = FakeGitHub(merged_commit_val="c" * 40)
    result = ig.step(task, gh2, loaded, PATTERNS, TODAY, True)

    assert result.action == "hold"
    assert result.reason == "task already merged"
    assert len(loaded["merges"]) == 1
    assert loaded["merges"][0]["sha"] == "c" * 40
    assert loaded["merges"][0]["item"] == "t1"
    assert gh2.merged_commit_calls == [(1, "local/t1", "a" * 40)]
    assert gh2.open_pr_calls == []
    assert gh2.merge_calls == []


def test_no_duplicate_record_on_subsequent_step(tmp_path: Path) -> None:
    """Test: a second step after resume does not create a second merge record."""
    gh = FakeGitHub(raise_merge=True)
    task = _make_task()
    ledger = _empty_ledger()

    with pytest.raises(OSError):
        ig.step(task, gh, ledger, PATTERNS, TODAY, True)

    ledger_path = str(tmp_path / "ledger.json")
    save_ledger(ledger_path, ledger)

    # Resume first time
    gh2 = FakeGitHub(merged_commit_val="c" * 40)
    ig.step(task, gh2, ledger, PATTERNS, TODAY, True)

    # Resume second time with a fresh fake
    gh3 = FakeGitHub(merged_commit_val="c" * 40)
    result = ig.step(task, gh3, ledger, PATTERNS, TODAY, True)

    assert result.action == "hold"
    assert result.reason == "task already merged"
    # Still only one merge record
    assert len(ledger["merges"]) == 1
    assert gh3.merged_commit_calls == []
    assert gh3.open_pr_calls == []
    assert gh3.merge_calls == []


def test_private_title_not_in_published_pr_body() -> None:
    """Test: the private task title never appears in the fake published PR title or body."""
    gh = FakeGitHub()
    task = _make_task(title="fix internal routing bug")
    ledger = _empty_ledger()

    ig.step(task, gh, ledger, PATTERNS, TODAY, True)

    _, pr_title, pr_body = gh.open_pr_calls[0]
    assert "internal" not in pr_title
    assert "internal" not in pr_body
    assert "routing" not in pr_title
    assert "routing" not in pr_body
    assert "fix" not in pr_title
    assert "fix" not in pr_body
