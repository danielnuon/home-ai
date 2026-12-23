"""Tests for draft job command, attempt routing, and restricted job refusal."""

from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from tests.aiplatform.test_local_queue_draft_jobs import (
    _completed_process,
    make,
    tq,
)


def test_draft_job_command(tmp_path: Path) -> None:
    """draft_attempt runs aiplatform.jobs with the correct command, env, timeout."""
    q = make(tmp_path, a="job: draft\n")
    task = q.load("a")
    task["minutes"] = 7

    fake_proc = MagicMock()
    fake_proc.terminate = MagicMock()

    with (
        patch.dict("os.environ", {"PATH": "/fake/bin"}),
        patch.object(tq.shim, "worker_up", return_value=True),
        patch.object(
            tq.shim,
            "start_shim",
            return_value=(fake_proc, "test-key", 12345),
        ),
        patch.object(tq.subprocess, "run") as mock_run,
    ):
        mock_run.return_value = _completed_process()

        result = tq.draft_attempt(task, q, q.root / "logs" / "a.log")

    assert result["ok"] is True

    # Check the subprocess.run call
    call_args = mock_run.call_args
    command = call_args[0][0]
    call_kwargs = call_args[1]
    assert command == [
        tq.shim.PLATFORM_PY,
        "-I",
        "-m",
        "aiplatform.jobs",
        "--spec",
        str(q.root / "tasks" / "a.md"),
        "--model-url",
        "http://127.0.0.1:12345",
    ]
    assert call_kwargs["env"] == {
        "PATH": "/fake/bin",
        "AIPLATFORM_SHIM_KEY": "test-key",
    }
    assert call_kwargs["timeout"] == 420
    assert call_kwargs["capture_output"] is True
    assert call_kwargs["text"] is True

    # Check the log file
    log_file = q.root / "logs" / "a.log"
    log_text = log_file.read_text()
    assert log_text == "job finished with exit status 0\n"


@pytest.mark.parametrize(
    "job,expected_mock",
    [
        ("draft", "draft"),
        ("triage", "draft"),
        ("summarize", "draft"),
        ("code", "code"),
    ],
)
def test_attempt_sends_jobs_to_the_right_runner(
    tmp_path: Path, job: str, expected_mock: str
) -> None:
    """attempt() routes draft/triage/summarize to draft_attempt and code to _run_code_path."""
    q = make(tmp_path, a=f"job: {job}\n")
    task = q.load("a")
    log = q.root / "logs" / "a.log"

    draft_mock = Mock(return_value={"ok": True, "branch": None, "note": "draft"})
    code_mock = Mock(return_value={"ok": True, "branch": "main", "note": "code"})

    with (
        patch.object(tq, "draft_attempt", draft_mock),
        patch.object(tq, "_run_code_path", code_mock),
    ):
        result = tq.attempt(task, "base", q, log, {})

    if job == "code":
        assert code_mock.called
        assert not draft_mock.called
        assert result == code_mock.return_value
    else:
        assert draft_mock.called
        assert not code_mock.called
        assert result == draft_mock.return_value


def test_attempt_without_job_key_goes_to_code(tmp_path: Path) -> None:
    """A task without a 'job' key defaults to code and goes to _run_code_path."""
    q = make(tmp_path, a="")
    task = q.load("a")
    # Remove the job key if present
    task.pop("job", None)
    log = q.root / "logs" / "a.log"

    draft_mock = Mock(return_value={"ok": True, "branch": None, "note": "draft"})
    code_mock = Mock(return_value={"ok": True, "branch": "main", "note": "code"})

    with (
        patch.object(tq, "draft_attempt", draft_mock),
        patch.object(tq, "_run_code_path", code_mock),
    ):
        result = tq.attempt(task, "base", q, log, {})

    assert code_mock.called
    assert not draft_mock.called
    assert result == code_mock.return_value


def test_restricted_job_is_refused_for_good(tmp_path: Path) -> None:
    """A task with data_class: restricted raises AttemptFailed with final=True."""
    q = make(tmp_path, a="job: draft\ndata_class: restricted\n")
    task = q.load("a")
    log = q.root / "logs" / "a.log"

    shim_mock = Mock()

    with (
        patch.object(tq.shim, "worker_up", shim_mock),
        pytest.raises(tq.AttemptFailed, match="restricted jobs are not run by the queue yet"),
    ):
        tq.draft_attempt(task, q, log)

    assert shim_mock.called is False
