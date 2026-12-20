"""Tests for stale queue metadata detection before starting a draft."""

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
        text = f"---\nid: {task_id}\n{extra}---\n# Task {task_id}\n"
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
    ok: bool = True, error: str = "", draft: str = "x.md"
) -> subprocess.CompletedProcess:
    """A CompletedProcess with a JSON result."""
    import json

    result = {"ok": ok}
    if not ok:
        result["error"] = error
    if ok:
        result["draft"] = draft
    return subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout=json.dumps(result),
        stderr="",
    )


class TestStaleIdentity:
    """Tests that draft_attempt refuses stale queue metadata before starting a draft."""

    def _make_task(self, tmp_path: Path, extra: str) -> tuple[Any, dict[str, Any]]:
        """Create a queue and return (queue, task) with the given extra front matter."""
        q = make(
            tmp_path, a=f"job: draft\npersona: reviewer\ndata_class: public\nminutes: 5\n{extra}"
        )
        task = q.load("a")
        return q, task

    def test_stale_id_raises_final(self, tmp_path: Path) -> None:
        """Changing id in the saved task file raises AttemptFailed with final=True."""
        q, task = self._make_task(tmp_path, "")
        log = tmp_path / "log"

        # Replace id in the saved task file
        task_file = q.root / "tasks" / "a.md"
        text = task_file.read_text()
        text = text.replace("id: a", "id: tampered")
        task_file.write_text(text)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=False),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert exc_info.value.final is True

    def test_stale_persona_raises_final(self, tmp_path: Path) -> None:
        """Changing persona in the saved task file raises AttemptFailed with final=True."""
        q, task = self._make_task(tmp_path, "")
        log = tmp_path / "log"

        # Replace persona in the saved task file
        task_file = q.root / "tasks" / "a.md"
        text = task_file.read_text()
        text = text.replace("persona: reviewer", "persona: tampered")
        task_file.write_text(text)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=False),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert exc_info.value.final is True

    def test_stale_job_raises_final(self, tmp_path: Path) -> None:
        """Changing job in the saved task file raises AttemptFailed with final=True."""
        q, task = self._make_task(tmp_path, "")
        log = tmp_path / "log"

        # Replace job in the saved task file
        task_file = q.root / "tasks" / "a.md"
        text = task_file.read_text()
        text = text.replace("job: draft", "job: tampered")
        task_file.write_text(text)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=False),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert exc_info.value.final is True

    def test_stale_data_class_raises_final(self, tmp_path: Path) -> None:
        """Changing data_class in the saved task file raises AttemptFailed with final=True."""
        q, task = self._make_task(tmp_path, "")
        log = tmp_path / "log"

        # Replace data_class in the saved task file
        task_file = q.root / "tasks" / "a.md"
        text = task_file.read_text()
        text = text.replace("data_class: public", "data_class: tampered")
        task_file.write_text(text)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=False),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert exc_info.value.final is True

    def test_unknown_job_is_refused(self, tmp_path: Path) -> None:
        """An unknown job (queue-unknown placeholder) is refused with final=True."""
        q, task = self._make_task(tmp_path, "job: queue-unknown\n")
        log = tmp_path / "log"

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=False),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert exc_info.value.final is True

    def test_worker_up_returns_false_asserts_zero_calls(self, tmp_path: Path) -> None:
        """worker_up should return False and assert zero calls before any worker call."""
        q, task = self._make_task(tmp_path, "")
        log = tmp_path / "log"

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=False) as mock_up,
            unittest.mock.patch.object(tq.shim, "start_shim") as mock_start,
            unittest.mock.patch.object(tq.subprocess, "run") as mock_run,
            pytest.raises(tq.AttemptFailed),
        ):
            tq.draft_attempt(task, q, log)

        # worker_up was called and returned False
        mock_up.assert_called_once()
        # start_shim and subprocess.run should NOT be called
        mock_start.assert_not_called()
        mock_run.assert_not_called()
