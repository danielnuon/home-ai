"""Tests for draft/triage/summarize jobs in the local task queue."""

import importlib.util
import subprocess
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def make(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword (id -> extra front matter lines)."""
    q = tq.Queue(tmp_path / "q")
    for task_id, extra in specs.items():
        # Ensure persona, data_class, and minutes are present
        if "persona:" not in extra:
            extra = f"persona: reviewer\n{extra}"
        if "data_class:" not in extra:
            extra = f"data_class: public\n{extra}"
        if "minutes:" not in extra:
            extra = f"minutes: 5\n{extra}"
        text = (
            f"---\nid: {task_id}\n{extra}---\n# Task {task_id}\n"
            f"## Instructions\nA synthetic instruction sentence.\n"
        )
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def _fake_proc(terminate_calls: list) -> MagicMock:
    """A fake subprocess.Popen that records terminate() calls."""
    proc = MagicMock()
    proc.terminate = MagicMock(side_effect=lambda: terminate_calls.append(1))
    proc.poll = MagicMock(return_value=None)
    return proc


def _completed_process(
    ok: bool = True,
    error: str = "",
    draft: str = "drafts/2026-01-02-draft-example-a.md",
    cls: str = "public",
) -> subprocess.CompletedProcess:
    """A CompletedProcess with a JSON result."""
    import json

    result = {"ok": ok}
    if not ok:
        result["error"] = error
    if ok:
        result["draft"] = draft
        result["cls"] = cls
    return subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout=json.dumps(result),
        stderr="",
    )


class TestDraftAttempt:
    """Tests for draft_attempt (non-code jobs)."""

    def test_draft_job_runs_aiplatform_jobs_not_git(self, tmp_path: Path) -> None:
        """A job: draft task never runs git or run.py; it runs aiplatform.jobs."""
        q = make(tmp_path, a="job: draft\n")
        task = q.load("a")
        log = tmp_path / "log"

        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)
        fake_p.key = "test-key"
        fake_p.port = 12345

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(
                tq.subprocess, "run", return_value=_completed_process()
            ) as mock_run,
        ):
            tq.draft_attempt(task, q, log)

        # Verify subprocess.run was called with aiplatform.jobs, not git or run.py
        mock_run.assert_called_once()
        call_args = mock_run.call_args
        cmd = call_args[1]["env"] if "env" in call_args[1] else call_args[0][1].get("env", {})
        args = call_args[1].get("args", call_args[0][0])
        assert "aiplatform.jobs" in args
        assert "--spec" in args
        assert "--model-url" in args
        # Key should be in env, not in command
        assert "AIPLATFORM_SHIM_KEY" in cmd
        assert "test-key" in str(cmd)
        assert "test-key" not in str(args)

    def test_draft_success_note(self, tmp_path: Path) -> None:
        """Success gives ok, branch None and note internal/drafts/2026-01-02-draft-example-a.md."""
        q = make(tmp_path, a="job: draft\ndata_class: internal\n")
        task = q.load("a")
        log = tmp_path / "log"

        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(
                tq.subprocess,
                "run",
                return_value=_completed_process(
                    draft="drafts/2026-01-02-draft-example-a.md", cls="internal"
                ),
            ),
        ):
            result = tq.draft_attempt(task, q, log)

        assert result["ok"] is True
        assert result["branch"] is None
        assert result["note"] == "draft internal/drafts/2026-01-02-draft-example-a.md"

    def test_restricted_data_class_fails_final(self, tmp_path: Path) -> None:
        """data_class: restricted fails final without starting the shim."""
        q = make(tmp_path, a="job: draft\ndata_class: restricted\n")
        task = q.load("a")
        log = tmp_path / "log"

        # Restricted data_class fails before checking worker_up or starting shim
        with pytest.raises(tq.AttemptFailed) as exc_info:
            tq.draft_attempt(task, q, log)

        assert exc_info.value.final is True
        assert "restricted jobs are not run by the queue yet" in str(exc_info.value)

    def test_worker_down_fails_infra(self, tmp_path: Path) -> None:
        """Worker down fails with infra True."""
        q = make(tmp_path, a="job: draft\n")
        task = q.load("a")
        log = tmp_path / "log"

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=False),
            unittest.mock.patch.object(tq.shim, "start_shim"),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert exc_info.value.infra is True
        assert "the MLX worker is not up" in str(exc_info.value)

    def test_job_error_fails(self, tmp_path: Path) -> None:
        """Job answer ok: false fails with a nonempty generic explanation."""
        q = make(tmp_path, a="job: draft\n")
        task = q.load("a")
        log = tmp_path / "log"

        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(
                tq.subprocess,
                "run",
                return_value=_completed_process(ok=False, error="model error xyz"),
            ),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert "model error xyz" not in str(exc_info.value)
        assert fake_p.terminate.called

    def test_no_json_fails(self, tmp_path: Path) -> None:
        """No JSON fails 'job gave no result'."""
        q = make(tmp_path, a="job: draft\n")
        task = q.load("a")
        log = tmp_path / "log"

        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(
                tq.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    args=[], returncode=0, stdout="", stderr=""
                ),
            ),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert "job gave no result" in str(exc_info.value)
        assert fake_p.terminate.called

    def test_timeout_fails(self, tmp_path: Path) -> None:
        """Timeout fails 'job timed out'."""
        q = make(tmp_path, a="job: draft\n")
        task = q.load("a")
        log = tmp_path / "log"

        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(
                tq.subprocess, "run", side_effect=subprocess.TimeoutExpired(cmd=[], timeout=300)
            ),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert "job timed out" in str(exc_info.value)
        assert fake_p.terminate.called

    def test_code_task_still_runs_old_way(self, tmp_path: Path) -> None:
        """A job: code task still goes the old way."""
        q = make(tmp_path, a="job: code\n")
        task = q.load("a")
        log = tmp_path / "log"

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(tq.shim, "start_shim"),
            unittest.mock.patch.object(
                tq,
                "run_agent",
                return_value=({"exit_status": "Submitted", "files_touched": ["a.py"]}, ""),
            ) as mock_run,
            unittest.mock.patch.object(tq, "sh", return_value=0),
            unittest.mock.patch.object(tq, "verify", return_value=(True, "checks passed")),
            unittest.mock.patch.object(tq, "publish", return_value=(True, "local/a")),
            unittest.mock.patch.object(tq, "published_commit", return_value="a" * 40),
        ):
            result = tq.attempt(task, "origin/main", q, log, {})

        assert result["ok"] is True
        assert result["branch"] == "local/a"
        mock_run.assert_called_once()
