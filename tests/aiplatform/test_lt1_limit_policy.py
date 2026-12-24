"""Tests for the limit policy: TimeExceeded and repeated LimitsExceeded block immediately."""

import importlib.util
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

GOOD = """---
id: {id}
allowed_paths:
  - src/real.py
  - tests/aiplatform/test_new.py
checks:
  - '! grep -n "a\\|b" src/real.py'
---
# Task {id}
"""


def _queue(tmp_path: Path, exists: bool = True) -> Any:
    q = tq.Queue(tmp_path / "q")
    q.path_exists = lambda path: exists and path == "src/real.py"  # type: ignore[method-assign]
    return q


def _drop(q: Any, task_id: str, text: str) -> dict[str, Any]:
    (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q.load(task_id)


def _finish(q: Any, task_id: str, **outcome: Any) -> dict[str, Any]:
    task = q.load(task_id)
    task.update(state="running", attempts=task["attempts"] + 1)
    q.save(task, "test")
    q.finish(q.load(task_id), {"ok": False, **outcome})
    return q.load(task_id)


def test_time_exceeded_blocks_immediately(tmp_path: Path) -> None:
    """A TimeExceeded on the first attempt blocks with max_attempts 2."""
    q = _queue(tmp_path)
    _drop(q, "t", GOOD.format(id="t"))
    task = _finish(q, "t", exit_status="TimeExceeded", note="timed out")
    assert task["state"] == "blocked"
    assert task["max_attempts"] == 2
    assert task["note"].startswith(tq.SPLIT_NOTE)
    assert "TimeExceeded" in task["note"]


def test_limits_then_time_exceeded_blocks(tmp_path: Path) -> None:
    """One LimitsExceeded leaves pending; a later TimeExceeded blocks it."""
    q = _queue(tmp_path)
    _drop(q, "l", GOOD.format(id="l").replace("id: l", "id: l\nsteps: 100\nminutes: 40"))
    task = _finish(q, "l", exit_status="LimitsExceeded", note="agent ended LimitsExceeded")
    assert task["state"] == "pending"
    task = _finish(q, "l", exit_status="TimeExceeded", note="timed out")
    assert task["state"] == "blocked"
    assert task["note"].startswith(tq.SPLIT_NOTE)
    assert "TimeExceeded" in task["note"]


def test_bonus_attempt_then_limits_exceeded_blocks(tmp_path: Path) -> None:
    """Ordinary failure, then LimitsExceeded on last attempt gets bonus; second blocks."""
    q = _queue(tmp_path)
    _drop(q, "b", GOOD.format(id="b").replace("id: b", "id: b\nsteps: 100\nminutes: 40"))
    # First attempt: ordinary failure
    task = _finish(q, "b", exit_status="Submitted", note="check failed")
    assert task["state"] == "pending"
    # Second attempt: LimitsExceeded on last attempt (max_attempts=2)
    task = _finish(q, "b", exit_status="LimitsExceeded", note="agent ended LimitsExceeded")
    assert task["state"] == "pending"
    assert task["max_attempts"] == 3
    assert task.get("bonus_attempt") is True
    # Third attempt (bonus): LimitsExceeded again -> blocks
    task = _finish(q, "b", exit_status="LimitsExceeded", note="agent ended LimitsExceeded")
    assert task["state"] == "blocked"
    assert task["note"].startswith(tq.SPLIT_NOTE)


def test_two_ordinary_failures_block_without_split_note(tmp_path: Path) -> None:
    """Two ordinary failures block as before, and the note does not start with SPLIT_NOTE."""
    q = _queue(tmp_path)
    _drop(q, "o", GOOD.format(id="o"))
    for _ in range(2):
        task = _finish(q, "o", exit_status="Submitted", note="check failed")
    assert task["state"] == "blocked"
    assert not task["note"].startswith(tq.SPLIT_NOTE)


def test_infra_time_exceeded_does_not_block(tmp_path: Path) -> None:
    """An infra failure with exit_status TimeExceeded does not block (infra keeps its own rule)."""
    q = _queue(tmp_path)
    _drop(q, "i", GOOD.format(id="i"))
    task = _finish(q, "i", infra=True, exit_status="TimeExceeded", note="infra timed out")
    assert task["state"] == "pending"
    assert not task["note"].startswith(tq.SPLIT_NOTE)


def test_time_exceeded_with_feedback_saves_no_retry(tmp_path: Path) -> None:
    """A TimeExceeded with feedback blocks and saves no auto_retry event."""
    import json

    q = _queue(tmp_path)
    _drop(q, "tf", GOOD.format(id="tf").replace("id: tf", "id: tf\nsteps: 100\nminutes: 40"))
    task = _finish(q, "tf", exit_status="TimeExceeded", feedback=True, note="timed out")
    assert task["state"] == "blocked"
    events = [
        json.loads(x)["event"] for x in (tmp_path / "q" / "events.jsonl").read_text().splitlines()
    ]
    assert events.count("auto_retry") == 0


def test_two_limits_on_last_attempt_get_no_bonus(tmp_path: Path) -> None:
    """Two LimitsExceeded in a row block on the second, no bonus and no auto_retry."""
    import json

    q = _queue(tmp_path)
    _drop(q, "tl", GOOD.format(id="tl").replace("id: tl", "id: tl\nsteps: 100\nminutes: 40"))
    task = _finish(q, "tl", exit_status="LimitsExceeded", note="agent ended LimitsExceeded")
    assert task["state"] == "pending"
    task = _finish(q, "tl", exit_status="LimitsExceeded", note="agent ended LimitsExceeded")
    assert task["state"] == "blocked"
    assert task["max_attempts"] == 2
    assert not task.get("bonus_attempt")
    events = [
        json.loads(x)["event"] for x in (tmp_path / "q" / "events.jsonl").read_text().splitlines()
    ]
    assert events.count("auto_retry") == 0


def test_rewritten_spec_starts_a_new_count(tmp_path: Path) -> None:
    """A rewritten spec starts a new count, so older limits don't block."""
    q = _queue(tmp_path)
    text = GOOD.format(id="r").replace("id: r", "id: r\nsteps: 100\nminutes: 40")
    _drop(q, "r", text)
    task = _finish(q, "r", exit_status="LimitsExceeded", note="limit")
    assert task["state"] == "pending"
    # Rewrite the spec with "Smaller.\n" added
    text2 = text + "Smaller.\n"
    _drop(q, "r", text2)
    task = _finish(q, "r", exit_status="LimitsExceeded", note="limit")
    assert task["state"] == "pending"
    task = _finish(q, "r", exit_status="LimitsExceeded", note="limit")
    assert task["state"] == "blocked"


def test_infra_failure_between_limits_still_blocks(tmp_path: Path) -> None:
    """An infra failure between limits does not reset the count."""
    q = _queue(tmp_path)
    text = GOOD.format(id="r").replace("id: r", "id: r\nsteps: 100\nminutes: 40")
    _drop(q, "r", text)
    task = _finish(q, "r", exit_status="LimitsExceeded", note="limit")
    assert task["state"] == "pending"
    task = _finish(q, "r", infra=True, note="worker down")
    assert task["state"] == "pending"
    task = _finish(q, "r", exit_status="LimitsExceeded", note="limit")
    assert task["state"] == "blocked"


def test_older_limit_is_ignored_on_the_second_attempt(tmp_path: Path) -> None:
    """A step limit before the rewrite stays out of the count on the second attempt."""
    q = _queue(tmp_path)
    text = GOOD.format(id="r").replace("id: r", "id: r\nsteps: 100\nminutes: 40")
    _drop(q, "r", text)
    task = _finish(q, "r", exit_status="LimitsExceeded", note="limit")
    assert task["state"] == "pending"
    # Rewrite the spec with "Smaller.\n" added
    text2 = text + "Smaller.\n"
    _drop(q, "r", text2)
    task = _finish(q, "r", exit_status="Submitted", note="check failed")
    assert task["state"] == "pending"
    task = _finish(q, "r", exit_status="LimitsExceeded", note="limit")
    assert task["state"] == "pending"
