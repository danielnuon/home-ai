"""Tests for queue usage handoff from runner to metrics."""

import importlib.util
import json
import subprocess
from pathlib import Path

from tests.aiplatform.test_local_queue_metrics import queue_with


def test_usage_handoff_from_runner(tmp_path: Path) -> None:
    """Test that usage from runner result is written to metrics.jsonl."""
    _PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
    _SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
    assert _SPEC is not None and _SPEC.loader is not None
    tq = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(tq)

    q = queue_with(
        tmp_path,
        demo="---\nid: demo\n---\n# A task\n\nBody.\n",
    )
    task = q.claim(q.load("demo"))

    result = {
        "exit_status": "LimitsExceeded",
        "steps": 5,
        "minutes": 1.5,
        "task_dir": "x",
        "model": "m/one",
        "usage": {"calls": 2, "tokens_in": 200, "cached_tokens": 80, "tokens_out": 20},
    }

    def mock_run_agent(*a):
        return (result, "")

    def mock_subprocess_run(cmd, *args, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    from unittest import mock

    def mock_preflight(*a):
        return (True, "")

    with (
        mock.patch.object(tq, "run_agent", mock_run_agent),
        mock.patch.object(tq.subprocess, "run", mock_subprocess_run),
        mock.patch.object(tq, "preflight", mock_preflight),
    ):
        outcome = tq.execute(task, "origin/main", q)
        q.finish(task, outcome)

    metrics_path = q.root / "metrics.jsonl"
    m = json.loads(metrics_path.read_text().strip())

    assert m["result"] == "failed"
    assert m["exit_status"] == "LimitsExceeded"
    assert m["steps"] == 5
    assert m["minutes"] == 1.5
    assert m["model"] == "m/one"
    assert m["calls"] == 2
    assert m["tokens_in"] == 200
    assert m["cached_tokens"] == 80
    assert m["tokens_out"] == 20
    assert outcome["task_dir"] == "x"
