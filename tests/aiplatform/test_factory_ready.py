"""Tests for the integrator's ready and pr_text functions."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "integrator.py"
_LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_LOCAL_CODER))
_SPEC = importlib.util.spec_from_file_location("integrator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ig = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ig
_SPEC.loader.exec_module(ig)

Task = ig.Task
ready = ig.ready
pr_text = ig.pr_text


def test_ready_single_task() -> None:
    """A task with state review, review approve and all five fields."""
    status = [
        {
            "state": "review",
            "review": "approve",
            "id": "abc",
            "title": "Write it",
            "branch": "local/abc",
            "sha": "f" * 40,
            "risk": "R0",
        }
    ]
    result = ready(status)
    assert len(result) == 1
    assert result[0] == Task(
        id="abc",
        title="Write it",
        branch="local/abc",
        sha="f" * 40,
        risk="R0",
    )


@pytest.mark.parametrize(
    "task_dict",
    [
        {
            "state": "running",
            "review": "approve",
            "id": "x",
            "title": "t",
            "branch": "b",
            "sha": "s",
            "risk": "R0",
        },
        {
            "state": "review",
            "review": "changes",
            "id": "x",
            "title": "t",
            "branch": "b",
            "sha": "s",
            "risk": "R0",
        },
        {
            "state": "review",
            "review": "approve",
            "id": "x",
            "title": "t",
            "branch": "b",
            "risk": "R0",
        },
        {
            "state": "review",
            "review": "approve",
            "id": "x",
            "title": "",
            "branch": "b",
            "sha": "s",
            "risk": "R0",
        },
        {
            "state": "review",
            "review": "approve",
            "id": "x",
            "title": "t",
            "branch": "b",
            "sha": "s",
            "risk": 42,
        },
    ],
)
def test_ready_skips_invalid(task_dict: dict) -> None:
    """State running, review changes, missing sha, empty title, non-string risk."""
    result = ready([task_dict])
    assert result == []


def test_ready_order_kept() -> None:
    """Order is kept: three ready tasks come back in input order."""
    status = [
        {
            "state": "review",
            "review": "approve",
            "id": "a",
            "title": "A",
            "branch": "local/a",
            "sha": "a" * 40,
            "risk": "R0",
        },
        {
            "state": "review",
            "review": "approve",
            "id": "b",
            "title": "B",
            "branch": "local/b",
            "sha": "b" * 40,
            "risk": "R1",
        },
        {
            "state": "review",
            "review": "approve",
            "id": "c",
            "title": "C",
            "branch": "local/c",
            "sha": "c" * 40,
            "risk": "R2",
        },
    ]
    result = ready(status)
    assert len(result) == 3
    assert result[0].id == "a"
    assert result[1].id == "b"
    assert result[2].id == "c"


def test_pr_text_basic() -> None:
    """pr_text gives title and three body lines joined by newline."""
    task = Task("abc", "Write it", "local/abc", "f" * 40, "R0")
    title, body = pr_text(task)
    assert title == "abc: Write it"
    expected_body = (
        "Factory task abc, risk R0."
        "\nReviewed head: " + "f" * 40 + "."
        "\nMerged by the integrator after the required ci check."
    )
    assert body == expected_body


def test_pr_text_title_cut() -> None:
    """A 100-char title is cut so the whole PR title is exactly 72 chars."""
    long_id = "a" * 30
    long_title = "b" * 70
    task = Task(long_id, long_title, "local/x", "x" * 40, "R0")
    title, _ = pr_text(task)
    assert len(title) == 72
