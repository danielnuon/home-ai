"""Tests for public-only data_class enforcement on code jobs."""

import importlib.util
from pathlib import Path
from typing import Any

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)
sc = tq.spec_check


def spec(task_id: str, extra: str = "", title: str = "A task") -> str:
    """A minimal task spec with front matter."""
    return f"---\nid: {task_id}\n{extra}---\n# {title}\n\nBody.\n"


def _fake_sh(cmd: list[str], log: Path, timeout: int = 180) -> bool:
    """Fake sh that records calls and returns 0 by default."""
    _fake_sh.calls.append(cmd)  # type: ignore[attr-defined]
    return False


def _fake_sh_fail(cmd: list[str], log: Path, timeout: int = 180) -> bool:
    """Fake sh that records calls and returns 1 (failure)."""
    _fake_sh_fail.calls.append(cmd)  # type: ignore[attr-defined]
    return True


# --- spec_check.problems tests ---


def test_code_job_public_data_class_ok() -> None:
    """A code job with data_class: public has no data-class problem."""
    problems = sc.problems(spec("a", "data_class: public\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == []


def test_code_job_quoted_public_ok() -> None:
    """A code job with data_class: "public" (quoted) has no data-class problem."""
    problems = sc.problems(spec("a", 'data_class: "public"\n'), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == []


def test_code_job_internal_problem() -> None:
    """data_class: internal gives the new problem text once."""
    problems = sc.problems(spec("a", "data_class: internal\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_code_job_restricted_problem() -> None:
    """data_class: restricted gives the new problem text once."""
    problems = sc.problems(spec("a", "data_class: restricted\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_code_job_Public_problem() -> None:
    """data_class: Public (capital P) gives the new problem text once."""
    problems = sc.problems(spec("a", "data_class: Public\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_code_job_empty_data_class_problem() -> None:
    """data_class: (empty) gives the new problem text once."""
    problems = sc.problems(spec("a", "data_class: \n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_code_job_no_data_class_refused() -> None:
    """A code spec with no data_class line gets the data-class problem."""
    problems = sc.problems(spec("a"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_draft_job_no_data_class_problem() -> None:
    """A spec with job: draft and data_class: internal gets no data-class problem."""
    problems = sc.problems(spec("a", "job: draft\ndata_class: internal\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == []


# --- publish tests ---


def test_publish_internal_refused() -> None:
    """Publish with data_class 'internal' returns refused and sh was never called."""
    _fake_sh.calls = []
    orig_sh = tq.sh
    tq.sh = _fake_sh
    try:
        task: dict[str, Any] = {"id": "a", "data_class": "internal"}
        result: dict[str, Any] = {"task_dir": "/tmp/x", "model": "test", "base": "abc"}
        ok, note = tq.publish(task, result, Path("/tmp/log"))
        assert ok is False
        assert note == "refused: only public code jobs are pushed"
        assert _fake_sh.calls == []
    finally:
        tq.sh = orig_sh


def test_publish_restricted_refused() -> None:
    """Publish with data_class 'restricted' returns refused and sh was never called."""
    _fake_sh.calls = []
    orig_sh = tq.sh
    tq.sh = _fake_sh
    try:
        task: dict[str, Any] = {"id": "a", "data_class": "restricted"}
        result: dict[str, Any] = {"task_dir": "/tmp/x", "model": "test", "base": "abc"}
        ok, note = tq.publish(task, result, Path("/tmp/log"))
        assert ok is False
        assert note == "refused: only public code jobs are pushed"
        assert _fake_sh.calls == []
    finally:
        tq.sh = orig_sh


def test_publish_unknown_refused() -> None:
    """Publish with data_class 'unknown' returns refused and sh was never called."""
    _fake_sh.calls = []
    orig_sh = tq.sh
    tq.sh = _fake_sh
    try:
        task: dict[str, Any] = {"id": "a", "data_class": "unknown"}
        result: dict[str, Any] = {"task_dir": "/tmp/x", "model": "test", "base": "abc"}
        ok, note = tq.publish(task, result, Path("/tmp/log"))
        assert ok is False
        assert note == "refused: only public code jobs are pushed"
        assert _fake_sh.calls == []
    finally:
        tq.sh = orig_sh


def test_publish_missing_data_class_refused() -> None:
    """Publish with missing data_class returns refused and sh was never called."""
    _fake_sh.calls = []
    orig_sh = tq.sh
    tq.sh = _fake_sh
    try:
        task: dict[str, Any] = {"id": "a"}
        result: dict[str, Any] = {"task_dir": "/tmp/x", "model": "test", "base": "abc"}
        ok, note = tq.publish(task, result, Path("/tmp/log"))
        assert ok is False
        assert note == "refused: only public code jobs are pushed"
        assert _fake_sh.calls == []
    finally:
        tq.sh = orig_sh


def test_publish_public_calls_sh() -> None:
    """Publish with 'public' calls sh and returns (True, 'local/<id>')."""
    _fake_sh.calls = []
    orig_sh = tq.sh
    tq.sh = _fake_sh
    try:
        task: dict[str, Any] = {"id": "a", "data_class": "public", "attempts": 1}
        result: dict[str, Any] = {"task_dir": "/tmp/x", "model": "test", "base": "abc"}
        ok, branch = tq.publish(task, result, Path("/tmp/log"))
        assert ok is True
        assert branch == "local/a"
        assert len(_fake_sh.calls) == 6
    finally:
        tq.sh = orig_sh


# --- _publish_or_fail tests ---


def test_publish_or_fail_internal_raises_final() -> None:
    """_publish_or_fail with an internal task raises AttemptFailed with final=True."""
    _fake_sh.calls = []
    orig_sh = tq.sh
    tq.sh = _fake_sh
    try:
        task: dict[str, Any] = {"id": "a", "data_class": "internal"}
        result: dict[str, Any] = {"task_dir": "/tmp/x", "model": "test", "base": "abc"}
        with pytest.raises(tq.AttemptFailed) as exc_info:
            tq._publish_or_fail(task, result, Path("/tmp/log"))
        assert exc_info.value.final is True
        assert exc_info.value.infra is False
    finally:
        tq.sh = orig_sh


def test_publish_or_fail_public_push_fails_raises_infra() -> None:
    """_publish_or_fail with a public task whose push fails raises with infra=True."""
    _fake_sh.calls = []
    _fake_sh_fail.calls = []
    orig_sh = tq.sh
    tq.sh = _fake_sh_fail
    try:
        task: dict[str, Any] = {"id": "a", "data_class": "public", "attempts": 1}
        result: dict[str, Any] = {"task_dir": "/tmp/x", "model": "test", "base": "abc"}
        with pytest.raises(tq.AttemptFailed) as exc_info:
            tq._publish_or_fail(task, result, Path("/tmp/log"))
        assert exc_info.value.infra is True
    finally:
        tq.sh = orig_sh


def test_publish_or_fail_public_success_returns_branch() -> None:
    """_publish_or_fail with a public task that pushes returns 'local/<id>'."""
    _fake_sh.calls = []
    orig_sh = tq.sh
    tq.sh = _fake_sh
    try:
        task: dict[str, Any] = {"id": "a", "data_class": "public", "attempts": 1}
        result: dict[str, Any] = {"task_dir": "/tmp/x", "model": "test", "base": "abc"}
        branch = tq._publish_or_fail(task, result, Path("/tmp/log"))
        assert branch == "local/a"
    finally:
        tq.sh = orig_sh
