"""The queue updates when its newest code passed CI, even if a later merge's CI still runs (su2)."""

import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

TIP, SECOND, THIRD, FOURTH = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
TREE = Path("/made-up/wt-queue")


def fake_git(
    monkeypatch: pytest.MonkeyPatch, commits: list[str], differs: str = "", code: int = 0
) -> list[list[str]]:
    """Answer rev-list with ``commits`` and say that ``differs`` holds other queue code."""
    calls: list[list[str]] = []

    def run(cmd: list[str], **options: Any) -> Any:
        assert options == {"capture_output": True, "text": True, "check": False, "timeout": 120}
        calls.append(cmd)
        if "rev-list" in cmd:
            return SimpleNamespace(returncode=code, stdout="\n".join(commits) + "\n")
        return SimpleNamespace(returncode=int(differs in cmd), stdout="")

    monkeypatch.setattr(tq.subprocess, "run", run)
    return calls


def test_lists_commits_until_the_queue_code_differs(monkeypatch: pytest.MonkeyPatch) -> None:
    """The list stops at the first commit with other code, even if an older one matches again."""
    calls = fake_git(monkeypatch, [TIP, SECOND, THIRD, FOURTH], differs=THIRD)
    assert tq.same_code_commits(TREE, TIP) == [TIP, SECOND]
    assert calls[0][3:] == ["rev-list", "--first-parent", "-n", "5", TIP]
    assert calls[1][3:] == ["diff", "--quiet", SECOND, TIP, "--", *tq.CODE_PATHS]
    assert all(cmd[:3] == ["git", "-C", str(TREE)] for cmd in calls)
    assert len(calls) == 3


def test_all_commits_with_the_same_code_are_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Merges that don't touch the queue's code all count."""
    fake_git(monkeypatch, [TIP, SECOND, THIRD], differs="none")
    assert tq.same_code_commits(TREE, TIP) == [TIP, SECOND, THIRD]


def test_only_the_tip_when_git_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed listing falls back to asking about the tip alone."""
    calls = fake_git(monkeypatch, [TIP, SECOND], differs="none", code=128)
    assert tq.same_code_commits(TREE, TIP) == [TIP]
    assert len(calls) == 1


@pytest.mark.parametrize("error", [OSError("no git"), subprocess.TimeoutExpired("git", 120)])
def test_only_the_tip_when_git_cannot_run(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """A git that can't start or hangs doesn't stop the queue."""

    def run(*_: Any, **__: Any) -> Any:
        raise error

    monkeypatch.setattr(tq.subprocess, "run", run)
    assert tq.same_code_commits(TREE, TIP) == [TIP]


@pytest.mark.parametrize(
    ("green", "asked", "ready"),
    [
        ({TIP, SECOND}, [TIP], TIP),
        ({SECOND}, [TIP, SECOND], TIP),
        ({THIRD}, [TIP, SECOND], None),
        (set(), [TIP, SECOND], None),
    ],
)
def test_update_ready(
    monkeypatch: pytest.MonkeyPatch, green: set[str], asked: list[str], ready: str | None
) -> None:
    """A green commit counts only with the tip's code, and the answer is always the tip."""
    seen: list[str] = []

    def is_green(sha: str) -> bool:
        seen.append(sha)
        return sha in green

    fake_git(monkeypatch, [TIP, SECOND, THIRD], differs=THIRD)
    monkeypatch.setattr(tq, "queue_code_update", lambda _: TIP)
    monkeypatch.setattr(tq, "main_ci_green", is_green)
    assert tq.update_ready(TREE) == ready
    assert seen == asked


def test_nothing_is_asked_without_new_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """After the restart the checkout holds the tip's code, so no second restart follows."""
    calls = fake_git(monkeypatch, [TIP])
    monkeypatch.setattr(tq, "queue_code_update", lambda _: None)
    monkeypatch.setattr(tq, "main_ci_green", lambda _: pytest.fail("asked GitHub"))
    assert tq.update_ready(TREE) is None
    assert calls == []
