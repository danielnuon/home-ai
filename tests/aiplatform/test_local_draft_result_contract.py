"""Tests for draft_attempt result contract and failure guards."""

import importlib.util
import json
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

_SENTINEL = "FAKE_SENTINEL_7f3a9b2c"


def make(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword (id -> extra front matter lines)."""
    q = tq.Queue(tmp_path / "q")
    for task_id, extra in specs.items():
        text = (
            f"---\nid: {task_id}\n{extra}---\n# Task {task_id}\n## Instructions\nWrite a sample.\n"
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
    draft: str = "x.md",
    returncode: int = 0,
    stderr: str = "",
) -> subprocess.CompletedProcess:
    """A CompletedProcess with a JSON result."""
    result: dict[str, Any] = {"ok": ok}
    if not ok:
        result["error"] = error
    if ok:
        result["draft"] = draft
        result["cls"] = "internal"
    return subprocess.CompletedProcess(
        args=[],
        returncode=returncode,
        stdout=json.dumps(result),
        stderr=stderr,
    )


def _make_task(tmp_path: Path) -> tuple[Any, Any, Path]:
    """Build a draft task and return (task, queue, log)."""
    q = make(tmp_path, a="persona: reviewer\njob: draft\ndata_class: internal\nminutes: 5\n")
    task = q.load("a")
    log = tmp_path / "log"
    return task, q, log


class TestDraftResultContract:
    """Tests for draft_attempt result contract and failure guards."""

    def _run_with_mocks(
        self,
        task: Any,
        q: Any,
        log: Path,
        proc_result: subprocess.CompletedProcess,
    ) -> tuple[Any, list[int]]:
        """Helper: patch shim and subprocess.run, run draft_attempt."""
        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(tq.subprocess, "run", return_value=proc_result),
        ):
            result = tq.draft_attempt(task, q, log)
        return result, terminate_calls

    def test_successful_draft_with_internal_class(self, tmp_path: Path) -> None:
        """Successful draft returns ok True, branch None, note with internal/drafts path."""
        task, q, log = _make_task(tmp_path)
        proc = _completed_process(
            ok=True,
            draft="drafts/2026-01-02-draft-example.md",
        )
        result, terminate_calls = self._run_with_mocks(task, q, log, proc)
        assert result["ok"] is True
        assert result["branch"] is None
        assert result["note"] == "draft internal/drafts/2026-01-02-draft-example.md"
        assert terminate_calls == [1]

    def test_successful_draft_with_stderr_warning(self, tmp_path: Path) -> None:
        """Successful draft with a stderr warning still succeeds."""
        task, q, log = _make_task(tmp_path)
        proc = _completed_process(
            ok=True,
            draft="drafts/2026-01-02-draft-example.md",
            stderr="warning: slow model\n",
        )
        result, terminate_calls = self._run_with_mocks(task, q, log, proc)
        assert result["ok"] is True
        assert result["branch"] is None
        assert result["note"] == "draft internal/drafts/2026-01-02-draft-example.md"
        assert terminate_calls == [1]

    def test_returncode_1_despite_ok_true_raises(self, tmp_path: Path) -> None:
        """Returncode 1 raises AttemptFailed even when ok is True."""
        task, q, log = _make_task(tmp_path)
        proc = _completed_process(
            ok=True,
            draft="drafts/2026-01-02-draft-example.md",
            returncode=1,
        )
        with pytest.raises(tq.AttemptFailed):
            self._run_with_mocks(task, q, log, proc)

    def test_missing_draft_raises(self, tmp_path: Path) -> None:
        """Missing draft field raises AttemptFailed."""
        task, q, log = _make_task(tmp_path)
        result_json = {"ok": True, "cls": "internal"}
        proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps(result_json),
            stderr="",
        )
        with pytest.raises(tq.AttemptFailed):
            self._run_with_mocks(task, q, log, proc)

    def test_missing_data_class_uses_default(self, tmp_path: Path) -> None:
        """Missing data_class raises AttemptFailed with default public class."""
        task, q, log = _make_task(tmp_path)
        proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps({"ok": True, "draft": "drafts/2026-01-02-draft-example.md"}),
            stderr="",
        )
        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)
        with (
            pytest.raises(tq.AttemptFailed),
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(tq.subprocess, "run", return_value=proc),
        ):
            tq.draft_attempt(task, q, log)
        assert terminate_calls == [1]

    def test_wrong_data_class_uses_task_class(self, tmp_path: Path) -> None:
        """Wrong data_class raises AttemptFailed with task class public."""
        task, q, log = _make_task(tmp_path)
        proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps(
                {"ok": True, "draft": "drafts/2026-01-02-draft-example.md", "cls": "public"}
            ),
            stderr="",
        )
        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)
        with (
            pytest.raises(tq.AttemptFailed),
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(tq.subprocess, "run", return_value=proc),
        ):
            tq.draft_attempt(task, q, log)
        assert terminate_calls == [1]

    def test_integer_ok_1_raises(self, tmp_path: Path) -> None:
        """Integer ok=1 (truthy but not bool True) raises AttemptFailed."""
        task, q, log = _make_task(tmp_path)
        result_json = {"ok": 1, "draft": "drafts/2026-01-02-draft-example.md", "cls": "internal"}
        proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps(result_json),
            stderr="",
        )
        with pytest.raises(tq.AttemptFailed):
            self._run_with_mocks(task, q, log, proc)

    def test_path_traversal_in_draft_raises(self, tmp_path: Path) -> None:
        """Path traversal in draft field raises AttemptFailed."""
        task, q, log = _make_task(tmp_path)
        proc = _completed_process(
            ok=True,
            draft="../../../etc/passwd",
        )
        with pytest.raises(tq.AttemptFailed):
            self._run_with_mocks(task, q, log, proc)

    def test_no_json_raises(self, tmp_path: Path) -> None:
        """No JSON in stdout raises AttemptFailed."""
        task, q, log = _make_task(tmp_path)
        proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="not json at all",
            stderr="",
        )
        with pytest.raises(tq.AttemptFailed):
            self._run_with_mocks(task, q, log, proc)

    def test_two_json_objects_raises(self, tmp_path: Path) -> None:
        """Two JSON objects in stdout raises AttemptFailed."""
        task, q, log = _make_task(tmp_path)
        first = json.dumps(
            {"ok": True, "draft": "drafts/2026-01-02-draft-example.md", "cls": "internal"}
        )
        second = json.dumps(
            {"ok": True, "draft": "drafts/2026-01-02-draft-example-batch.md", "cls": "internal"}
        )
        proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=first + "\n" + second,
            stderr="",
        )
        with pytest.raises(tq.AttemptFailed):
            self._run_with_mocks(task, q, log, proc)

    def test_sentinel_absent_from_outcome(self, tmp_path: Path) -> None:
        """Sentinel must not appear in successful outcome."""
        task, q, log = _make_task(tmp_path)
        proc = _completed_process(
            ok=True,
            draft="drafts/2026-01-02-draft-example.md",
            stderr=_SENTINEL,
        )
        result, _ = self._run_with_mocks(task, q, log, proc)
        assert _SENTINEL not in json.dumps(result)

    def test_sentinel_absent_from_exception_text(self, tmp_path: Path) -> None:
        """Sentinel must not appear in exception text for failures."""
        task, q, log = _make_task(tmp_path)
        proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps({"ok": False, "error": _SENTINEL}),
            stderr=_SENTINEL,
        )
        try:
            self._run_with_mocks(task, q, log, proc)
            pytest.fail("Expected AttemptFailed")
        except tq.AttemptFailed as exc:
            assert _SENTINEL not in str(exc)
            for p in tmp_path.rglob("*"):
                if p.is_file():
                    content = p.read_text()
                    assert _SENTINEL not in content

    def test_sentinel_absent_from_log_files(self, tmp_path: Path) -> None:
        """Sentinel must not appear in any log files under tmp_path."""
        task, q, log = _make_task(tmp_path)
        proc = _completed_process(
            ok=True,
            draft="drafts/2026-01-02-draft-example.md",
            stderr=_SENTINEL,
        )
        self._run_with_mocks(task, q, log, proc)
        for p in tmp_path.rglob("*"):
            if p.is_file():
                content = p.read_text()
                assert _SENTINEL not in content

    def test_proc_terminated_on_success(self, tmp_path: Path) -> None:
        """Fake proc.terminate is called on successful run."""
        task, q, log = _make_task(tmp_path)
        proc = _completed_process(
            ok=True,
            draft="drafts/2026-01-02-draft-example.md",
        )
        _, terminate_calls = self._run_with_mocks(task, q, log, proc)
        assert terminate_calls == [1]

    def test_proc_terminated_on_failure(self, tmp_path: Path) -> None:
        """Fake proc.terminate is called even when draft_attempt raises."""
        task, q, log = _make_task(tmp_path)
        proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="not json",
            stderr="",
        )
        terminate_calls: list[int] = []
        fake_p = _fake_proc(terminate_calls)
        with (
            pytest.raises(tq.AttemptFailed),
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ),
            unittest.mock.patch.object(tq.subprocess, "run", return_value=proc),
        ):
            tq.draft_attempt(task, q, log)
        assert terminate_calls == [1]
