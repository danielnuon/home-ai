---
id: ad13nt-f1
kind: tests
risk: R2
priority: 5
steps: 20
minutes: 20
data_class: public
depends_on: [ad13nt-rule-gaps]
allowed_paths:
  - tests/aiplatform/test_ad13_rule_gaps.py
checks:
  - python -c "import hashlib, pathlib; assert hashlib.sha256(pathlib.Path('tests/aiplatform/test_ad13_rule_gaps.py').read_bytes()).hexdigest() == '2de27baa9304abad03ce439dc2017a46e4dd5aab19c5e971bf398fb51e368000'"
  - python -m pytest -q tests/aiplatform/test_ad13_rule_gaps.py
  - ruff check tests/aiplatform/test_ad13_rule_gaps.py
  - ruff format --check tests/aiplatform/test_ad13_rule_gaps.py
  - mypy --follow-imports=silent tests/aiplatform/test_ad13_rule_gaps.py
---
# Make the Atlas rule tests prove their rules

## Goal
This is a finished edit. The test of a draining queue passed without its rule: the made-up id had underscores, so the queue refused that task and could never start it. The file also wrote and deleted status.json and frontier-reviews.jsonl in the current folder; now it uses temporary folders.

## Step 1
Run exactly this. It replaces the whole file.

```bash
cat > tests/aiplatform/test_ad13_rule_gaps.py <<'EOF_AD13'
"""Four rules about work sent through Atlas that no other test would miss."""

import importlib.util
import json
import sys
import threading
import time
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import patch

import pytest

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


def _task(id_: str, **kw: Any) -> dict[str, Any]:
    """A task record with the given id and extra fields."""
    return {"id": id_, **kw}


def _make_row(
    id_: str,
    sha: str = "a" * 40,
    state: str = "review",
    review: str = "approve",
    **extra: Any,
) -> dict[str, Any]:
    """Build a status row with all READY_FIELDS."""
    row: dict[str, Any] = {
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


def _write_status(path: Path, rows: list[dict[str, Any]]) -> None:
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


def _choose(ready: list[Any], _running: list[Any], free: int) -> list[Any]:
    """Simple choose: take the first free tasks from ready."""
    return list(ready)[:free]


def test_pick_three_workers_three_free_returns_two_then_atlas() -> None:
    """With 3 workers, 3 free, three ordinary tasks and atlas-1-a: first two ordinary then atlas-1-a."""
    ready = [_task("a"), _task("b"), _task("c"), _task("atlas-1-a")]
    running: list[dict[str, Any]] = []
    result = directed.pick(ready, running, free=3, workers=3, by_id={}, choose=_choose)
    assert [t["id"] for t in result] == ["a", "b", "atlas-1-a"]


def test_pick_two_workers_two_free_only_ordinary() -> None:
    """With 2 workers, 2 free, two ordinary tasks and atlas-1-a: only the two ordinary ones."""
    ready = [_task("a"), _task("b"), _task("atlas-1-a")]
    running: list[dict[str, Any]] = []
    result = directed.pick(ready, running, free=2, workers=2, by_id={}, choose=_choose)
    assert [t["id"] for t in result] == ["a", "b"]


def test_trusted_frontier_valid_then_bad_byte(tmp_path: Path) -> None:
    """One byte that isn't text, on a later line, takes back every approval in the file."""
    line = json.dumps({"id": "atlas-1-a", "verdict": "as_is"}).encode() + b"\n"
    verdicts = tmp_path / "frontier-reviews.jsonl"
    verdicts.write_bytes(line)
    assert list(local_review._trusted_frontier(tmp_path)) == ["atlas-1-a"]
    verdicts.write_bytes(line + b"\xff\n")
    assert local_review._trusted_frontier(tmp_path) == {}


@pytest.mark.parametrize("work_item", [" atlas-1", ""])
def test_review_snapshot_refuses_a_bad_work_item(tmp_path: Path, work_item: str) -> None:
    """Also on a row that isn't approved."""
    status = tmp_path / "status.json"
    _write_status(status, [_make_row("ob1", work_item="atlas-1", review="")])
    integrator._review_snapshot(status)
    _write_status(status, [_make_row("ob1", work_item=work_item, review="")])
    with pytest.raises(ValueError, match="invalid work item"):
        integrator._review_snapshot(status)


def test_a_draining_queue_starts_no_atlas_task(tmp_path: Path) -> None:
    """While a long task ends before a restart, a short task may start, but not Atlas's."""
    short = "minutes: 5\n"
    q = _make_queue(tmp_path, **{"long": "minutes: 60\n", "short": short, "atlas-1-a": short})
    waiting = ("short", "atlas-1-a")
    for task_id in waiting:
        q.save(q.load(task_id) | {"state": "blocked"}, "test")
    started: list[str] = []
    both, rest = threading.Event(), time.sleep

    def update_check() -> str | None:
        if "long" not in started:
            return None
        for task_id in waiting:
            q.save(q.load(task_id) | {"state": "pending"}, "test")
        return "abc123def456"

    def runner(task: dict[str, Any], _base: str, _queue: Any) -> dict[str, Any]:
        started.append(task["id"])
        if task["id"] == "long":
            both.wait(5)
        else:
            rest(0.2)  # time for a second task to start, if the queue let it
            both.set()
        return {"ok": True, "branch": "local/test"}

    with (
        patch("time.sleep", side_effect=lambda _seconds: rest(0.01)),
        patch.object(tq, "UPDATE_CHECK_S", 0),
    ):
        tq.supervise(q, workers=3, runner=runner, update_check=update_check)

    assert started == ["long", "short"]
    assert q.load("atlas-1-a")["state"] == "pending"
EOF_AD13
```

## Step 2
Run the checks. If the first one fails, the file was copied wrong: run step 1 again. If another fails, change nothing and say which one.

## Boundaries
Only the listed file. No network, no real queue folder.

## Done when
All checks pass. Then submit.
