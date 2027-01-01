"""Tests for four rules that currently have no test coverage."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import patch

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))


def _load(name: str) -> ModuleType:
    """Load scripts/local-coder/<name>.py by path."""
    spec = importlib.util.spec_from_file_location(f"factory_{name}", LOCAL_CODER / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


directed = _load("directed")
integrator = _load("integrator")
local_review = _load("local_review")

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def _task(id_: str, **kw) -> dict:
    """A task record with the given id and extra fields."""
    return {"id": id_, **kw}


def _make_row(
    id_: str,
    sha: str = "a" * 40,
    state: str = "review",
    review: str = "approve",
    **extra,
) -> dict:
    """Build a status row with all READY_FIELDS."""
    row: dict = {
        "id": id_,
        "title": "t",
        "branch": f"local/{id_}",
        "sha": sha,
        "risk": "R0",
        "state": state,
        "review": review,
    }
    row.update(extra)
    return row


def _write_status(path: Path, rows: list[dict]) -> None:
    """Write a status.json envelope."""
    path.write_text(json.dumps({"tasks": rows}, indent=2))


def _make_queue(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword (id -> extra front matter lines)."""
    q = tq.Queue(tmp_path / "q")
    for task_id, extra in specs.items():
        text = f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def _choose(ready, running, free):
    """Simple choose: take the first free tasks from ready."""
    return list(ready)[:free]


def test_pick_three_workers_three_free_returns_two_then_atlas() -> None:
    """With 3 workers, 3 free, three ordinary tasks and atlas-1-a: first two ordinary then atlas-1-a."""
    ready = [_task("a"), _task("b"), _task("c"), _task("atlas-1-a")]
    running: list[dict] = []
    result = directed.pick(ready, running, free=3, workers=3, by_id={}, choose=_choose)
    assert [t["id"] for t in result] == ["a", "b", "atlas-1-a"]


def test_pick_two_workers_two_free_only_ordinary() -> None:
    """With 2 workers, 2 free, two ordinary tasks and atlas-1-a: only the two ordinary ones."""
    ready = [_task("a"), _task("b"), _task("atlas-1-a")]
    running: list[dict] = []
    result = directed.pick(ready, running, free=2, workers=2, by_id={}, choose=_choose)
    assert [t["id"] for t in result] == ["a", "b"]


def test_trusted_frontier_valid_then_bad_byte() -> None:
    """A valid as_is line for atlas-1-a followed by 0xff yields an empty dict."""
    verdicts_path = Path("frontier-reviews.jsonl")
    lines = [json.dumps({"id": "atlas-1-a", "verdict": "as_is"})]
    lines_text = "\n".join(lines)
    raw = lines_text.encode("utf-8") + b"\xff"
    verdicts_path.write_bytes(raw)
    try:
        result = local_review._trusted_frontier(Path("."))
    finally:
        verdicts_path.unlink(missing_ok=True)
    assert result == {}


def test_review_snapshot_space_in_work_item() -> None:
    """A row with work_item ' atlas-1' (leading space) raises ValueError."""
    rows = [_make_row("ob1", work_item=" atlas-1", review="")]
    status_path = Path("status.json")
    _write_status(status_path, rows)
    try:
        with __import__("pytest").raises(ValueError, match="invalid work item"):
            integrator._review_snapshot(status_path)
    finally:
        status_path.unlink(missing_ok=True)


def test_review_snapshot_empty_work_item() -> None:
    """A row with work_item '' raises ValueError."""
    rows = [_make_row("ob1", work_item="", review="")]
    status_path = Path("status.json")
    _write_status(status_path, rows)
    try:
        with __import__("pytest").raises(ValueError, match="invalid work item"):
            integrator._review_snapshot(status_path)
    finally:
        status_path.unlink(missing_ok=True)


def test_drain_restart_excludes_atlas_but_allows_short_ordinary(tmp_path: Path) -> None:
    """During restart, atlas-1-a is not started but a short ordinary task is."""
    q = _make_queue(tmp_path, a="priority: 10\n", atlas_1_a="priority: 10\nminutes: 1\n")
    call_count = 0

    def fake_update_check() -> str | None:
        nonlocal call_count
        call_count += 1
        if call_count >= 2:
            return "abc123def456"
        return None

    runner_calls: list[str] = []

    def fake_runner(task: Any, base: str, queue: Any) -> Any:  # noqa: ARG001
        runner_calls.append(task["id"])
        return {"ok": True, "branch": "local/test"}

    with (
        patch("time.monotonic", side_effect=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]),
        patch("time.sleep", return_value=None),
        patch.object(tq, "UPDATE_CHECK_S", 0),
    ):
        tq.supervise(q, workers=2, runner=fake_runner, update_check=fake_update_check)

    assert runner_calls == ["a"]
