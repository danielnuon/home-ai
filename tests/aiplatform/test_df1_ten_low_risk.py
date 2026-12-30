"""Prove ten low-risk merge decisions with one shared mock ledger."""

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
    """A fake GitHub that records calls, validates heads, safe docs-only paths, and distinct merge SHAs."""

    def __init__(self) -> None:
        """Initialize the fake GitHub client."""
        self.open_pr_calls: list[tuple[str, str, str]] = []
        self.pr_head_calls: list[int] = []
        self.pr_files_calls: list[int] = []
        self.check_state_calls: list[str] = []
        self.merge_calls: list[tuple[int, str]] = []
        self.squash_shas: list[str] = []
        self._pr_number = 0
        self._merge_counter = 0
        self._pr_shas: dict[int, str] = {}

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Open a PR and return its number, extracting sha from body."""
        self._pr_number += 1
        self.open_pr_calls.append((head, title, body))
        pr_num = self._pr_number
        for line in body.split("\n"):
            if line.startswith("Reviewed head: "):
                sha = line[len("Reviewed head: ") :].rstrip(".")
                self._pr_shas[pr_num] = sha
                break
        return pr_num

    def pr_head(self, number: int) -> str:
        """Return the PR head commit."""
        self.pr_head_calls.append(number)
        return self._pr_shas.get(number, "a" * 40)

    def pr_files(self, number: int) -> list[str]:
        """Return the PR files."""
        self.pr_files_calls.append(number)
        return ["docs/edge.md"]

    def check_state(self, sha: str, name: str = "ci") -> str:
        """Return the CI check state."""
        self.check_state_calls.append(sha)
        return "success"

    def merged_commit(self, number: int, branch: str, sha: str) -> str | None:
        """Return the squash SHA if the PR was already merged, else None."""
        if number >= len(self.squash_shas):
            return None
        if self.open_pr_calls[number - 1][0] != branch:
            return None
        return self.squash_shas[number - 1]

    def merge(self, number: int, sha: str) -> str:
        """Merge the PR and return a distinct squash SHA based on 1000 + merge counter."""
        self._merge_counter += 1
        self.merge_calls.append((number, sha))
        squash_sha = format(1000 + self._merge_counter, "040x")
        self.squash_shas.append(squash_sha)
        return squash_sha


TODAY = date(2026, 1, 15)
TOMORROW = date(2026, 1, 16)
PATTERNS = ["config/"]


def _empty_ledger() -> dict[str, Any]:
    """Return a fresh ledger dict with the required fields."""
    return {"version": 1, "merges": [], "seeded": [], "prs": {}}


def _make_tasks(n: int) -> list[Task]:
    """Create n distinct R0 tasks with unique ids, branches and sha heads."""
    tasks: list[Task] = []
    for i in range(1, n + 1):
        tasks.append(
            Task(
                id=f"task-{i:02d}",
                title=f"Task {i}",
                branch=f"local/task-{i:02d}",
                sha=format(i, "040x"),
                risk="R0",
            )
        )
    return tasks


def _make_status(tasks: list[Task]) -> list[dict[str, str]]:
    """Convert tasks to status dicts for ready()."""
    return [
        {
            "id": t.id,
            "title": t.title,
            "branch": t.branch,
            "sha": t.sha,
            "risk": t.risk,
            "state": "review",
            "review": "approve",
        }
        for t in tasks
    ]


def test_ten_low_risk_merges_eleventh_held() -> None:
    """Test: ten R0 merges succeed, eleventh held by daily limit."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(11)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)
    assert len(ready_tasks) == 11

    decisions: list[str] = []
    for task in ready_tasks:
        decision = ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )
        decisions.append(decision.action)

    assert decisions[:10] == ["merge"] * 10
    assert decisions[10] == "hold"
    for i in range(10):
        assert ledger["merges"][i]["sha"] == gh.squash_shas[i]
        assert ledger["merges"][i]["item"] == f"task-{i + 1:02d}"
        assert ledger["merges"][i]["risk"] == "R0"
        assert ledger["merges"][i]["date"] == TODAY.isoformat()
        assert gh.merge_calls[i][1] != gh.squash_shas[i]


def test_held_task_merges_next_day() -> None:
    """Test: the held task merges when run on the next day."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(11)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks[:10]:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    eleventh = ready_tasks[10]
    decision = ig.step(
        eleventh,
        gh,
        ledger,
        patterns=PATTERNS,
        today=TODAY,
        allow_r1=False,
    )
    assert decision.action == "hold"
    assert decision.reason == "daily merge cap reached"

    decision = ig.step(
        eleventh,
        gh,
        ledger,
        patterns=PATTERNS,
        today=TOMORROW,
        allow_r1=False,
    )
    assert decision.action == "merge"
    assert len(ledger["merges"]) == 11
    assert ledger["merges"][10]["sha"] == gh.squash_shas[10]
    assert ledger["merges"][10]["item"] == "task-11"
    assert ledger["merges"][10]["risk"] == "R0"
    assert ledger["merges"][10]["date"] == TOMORROW.isoformat()
    assert gh.merge_calls[10][1] != gh.squash_shas[10]


def test_merge_shas_are_unique() -> None:
    """Test: each merge record has a distinct squash SHA."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    shas = [m["sha"] for m in ledger["merges"]]
    assert len(shas) == len(set(shas))


def test_all_task_ids_recorded() -> None:
    """Test: ten merge records match the ten task ids."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    recorded_ids = [m["item"] for m in ledger["merges"]]
    expected_ids = [t.id for t in tasks]
    assert recorded_ids == expected_ids


def test_all_risk_values_are_r0() -> None:
    """Test: all merge records have risk R0."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    risks = [m["risk"] for m in ledger["merges"]]
    assert risks == ["R0"] * 10


def test_all_dates_match_today() -> None:
    """Test: all merge records have the correct date."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    dates = [m["date"] for m in ledger["merges"]]
    assert dates == [TODAY.isoformat()] * 10


def test_prs_recorded_in_ledger() -> None:
    """Test: ledger prs map task ids to PR numbers."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    for task in tasks:
        assert task.id in ledger["prs"]
        assert isinstance(ledger["prs"][task.id], int)
        assert ledger["prs"][task.id] >= 1


def test_open_pr_calls_have_correct_head() -> None:
    """Test: open_pr calls use the task branch as head."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    for i, task in enumerate(tasks):
        assert gh.open_pr_calls[i][0] == task.branch


def test_check_state_calls_match_shas() -> None:
    """Test: check_state is called with each task sha."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    for i, task in enumerate(tasks):
        assert gh.check_state_calls[i] == task.sha


def test_merge_calls_match_pr_numbers() -> None:
    """Test: merge calls use the correct PR numbers."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    for i, task in enumerate(tasks):
        pr_num = ledger["prs"][task.id]
        assert gh.merge_calls[i][0] == pr_num


def test_dry_run_label() -> None:
    """Test: this is a dry run, never a live proof."""
    gh = FakeGitHub()
    ledger = _empty_ledger()
    tasks = _make_tasks(10)
    statuses = _make_status(tasks)

    ready_tasks = ig.ready(statuses)

    for task in ready_tasks:
        ig.step(
            task,
            gh,
            ledger,
            patterns=PATTERNS,
            today=TODAY,
            allow_r1=False,
        )

    assert len(gh.open_pr_calls) == 10
    assert len(gh.merge_calls) == 10
    assert len(ledger["merges"]) == 10
