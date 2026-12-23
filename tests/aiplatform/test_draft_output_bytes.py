"""Tests that non-UTF-8 bytes from a job do not leak into task notes or files."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from tests.aiplatform.test_local_queue_draft_jobs import make, tq

real_run = subprocess.run


def _run_with_fake_bytes(tmp_path: Path, use_stderr: bool) -> dict:
    """Run a draft job whose subprocess outputs non-UTF-8 bytes.

    * use_stderr=True  -> bytes go to sys.stderr.buffer (stdout has valid JSON)
    * use_stderr=False -> bytes go to sys.stdout.buffer (no valid JSON)

    Returns the outcome dict from tq.execute.
    """
    q = make(tmp_path, a="job: draft\n")
    task = q.load("a")

    if use_stderr:
        code = (
            "import sys, json\n"
            'sys.stderr.buffer.write(b"FAKE_MARKER \\xff")\n'
            "sys.stdout.buffer.write(json.dumps("
            '{"ok": True, "draft": "drafts/2026-01-02-draft-a.md", '
            '"cls": "public"}).encode())\n'
        )
    else:
        code = 'import sys\nsys.stdout.buffer.write(b"FAKE_MARKER \\xff")\n'

    def fake(cmd, **kwargs):
        return real_run([sys.executable, "-c", code], **kwargs)

    terminate_calls: list[int] = []
    fake_p = MagicMock()
    fake_p.terminate = MagicMock(side_effect=lambda: terminate_calls.append(1))

    with (
        unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
        unittest.mock.patch.object(tq.shim, "start_shim", return_value=(fake_p, "k", 1)),
        unittest.mock.patch.object(tq.subprocess, "run", fake),
    ):
        result = tq.execute(task, "", q)

    return result


def test_stderr_non_utf8_no_leak(tmp_path: Path) -> None:
    """Non-UTF-8 bytes on stderr should not appear in the outcome or on disk."""
    outcome = _run_with_fake_bytes(tmp_path, use_stderr=True)

    assert outcome["ok"] is True

    outcome_json = json.dumps(outcome)
    assert "FAKE_MARKER" not in outcome_json

    # Check no file under tmp_path contains FAKE_MARKER
    for p in tmp_path.rglob("*"):
        if p.is_file():
            content = p.read_bytes()
            assert b"FAKE_MARKER" not in content


def test_stdout_non_utf8_no_leak(tmp_path: Path) -> None:
    """Non-UTF-8 bytes on stdout should not appear in the outcome or on disk."""
    outcome = _run_with_fake_bytes(tmp_path, use_stderr=False)

    assert outcome["ok"] is False
    assert outcome["infra"] is False
    assert outcome["note"] == "job gave no result"

    outcome_json = json.dumps(outcome)
    assert "FAKE_MARKER" not in outcome_json

    # Check no file under tmp_path contains FAKE_MARKER
    for p in tmp_path.rglob("*"):
        if p.is_file():
            content = p.read_bytes()
            assert b"FAKE_MARKER" not in content
