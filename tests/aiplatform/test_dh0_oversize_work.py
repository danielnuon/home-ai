"""Test that oversized work items get blocked with a prompt-budget note."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import importlib.util

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def test_oversize_work_blocked(tmp_path, monkeypatch) -> None:
    """Oversized goal blocks the job; a small task stays pending."""
    monkeypatch.setattr(tq, "REPO", tmp_path / "noop-repo")
    q = tq.Queue(tmp_path / "q")
    item = "request-one"
    spec = (
        "---\n"
        "id: dh0-oversize\n"
        "data_class: public\n"
        "allowed_paths:\n"
        "  - tests/aiplatform/test_dh0_oversize_work.py\n"
        "checks:\n"
        "  - python -m pytest --collect-only -q tests/aiplatform/test_dh0_oversize_work.py\n"
        "---\n"
        "\n## Goal\n" + "x" * 85000 + "\n"
    )
    assert len(spec) > 85000
    q.add_work(item, "dh0-oversize", spec)
    task = q.load("dh0-oversize")
    assert task["state"] == "blocked"
    assert task["attempts"] == 0
    assert task["work_item"] == item
    assert "prompt budget" in task["note"]
    assert "x" * 100 not in task["note"]

    q.add_work("tiny", "dh0-small", "---\nid: dh0-small\ndata_class: public\n---\nbody\n")
    small = q.load("dh0-small")
    assert small["state"] == "pending"
