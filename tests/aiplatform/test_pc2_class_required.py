"""Tests for data_class: public requirement on code jobs (pc2)."""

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


# --- spec_check.problems tests ---


def test_code_job_no_data_class_gets_problem() -> None:
    """A minimal code spec with no data_class line gets exactly the problem text once."""
    problems = sc.problems(spec("a"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_code_job_public_data_class_ok() -> None:
    """A code spec with data_class: public gets no data-class problem."""
    problems = sc.problems(spec("a", "data_class: public\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == []


def test_draft_job_no_data_class_problem() -> None:
    """A spec with job: draft and no data_class gets no data-class problem."""
    problems = sc.problems(spec("a", "job: draft\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == []


def test_misspelled_data_class_space_before_colon() -> None:
    """data_class : restricted (space before colon) is not a class, so gets the problem."""
    problems = sc.problems(spec("a", "data_class : restricted\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_misspelled_data_class_hyphen() -> None:
    """data-class: restricted (hyphen) is not a class, so gets the problem."""
    problems = sc.problems(spec("a", "data-class: restricted\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_misspelled_data_class_quoted_key() -> None:
    r"""\"data_class\": restricted (quoted key) is not a class, so gets the problem."""
    problems = sc.problems(spec("a", '"data_class": restricted\n'), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_single_quoted_public_ok() -> None:
    """data_class: 'public' (single quotes) gets no problem."""
    problems = sc.problems(spec("a", "data_class: 'public'\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == []


def test_mismatched_quotes_gets_problem() -> None:
    r"""data_class: 'public\" (quotes that don't match) gets the problem."""
    problems = sc.problems(spec("a", "data_class: 'public\"\n"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


def test_problem_text_matches_pc1c() -> None:
    """The problem text is the same string pc1c uses."""
    problems = sc.problems(spec("a"), lambda p: True)
    dc_problems = [p for p in problems if "data_class" in p]
    assert dc_problems == [
        "a code job must be data_class: public (its branch is pushed to a public repository)"
    ]


# --- _run_code_path with internal task ---


def _fake_sh(cmd: list[str], log: Path, timeout: int = 180) -> bool:
    """Fake sh that records calls and returns 0 by default."""
    _fake_sh.calls.append(cmd)  # type: ignore[attr-defined]
    return False


def test_run_code_path_internal_task_raises_attempt_failed() -> None:
    """_run_code_path with an internal task raises AttemptFailed with final=True, no git push."""
    _fake_sh.calls = []
    orig_sh = tq.sh
    orig_run_agent = tq.run_agent
    orig_verify = tq.verify
    try:
        tq.sh = _fake_sh
        tq.run_agent = lambda *a, **k: (
            {"exit_status": "Submitted", "files_touched": ["src/x.py"]},
            "ok",
        )
        tq.verify = lambda *a, **k: (True, "ok")

        task: dict[str, Any] = {"id": "a", "data_class": "internal"}
        with pytest.raises(tq.AttemptFailed) as exc_info:
            tq._run_code_path(task, "main", tq.Queue(Path("/tmp/q")), Path("/tmp/log"), {})
        assert exc_info.value.final is True
        # No git push command reached sh
        push_cmds = [c for c in _fake_sh.calls if "push" in c]
        assert push_cmds == []
    finally:
        tq.sh = orig_sh
        tq.run_agent = orig_run_agent
        tq.verify = orig_verify
