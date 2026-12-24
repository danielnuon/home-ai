"""Tests for the live worker count: the supervisor reads ``<root>/workers`` on every pass (ac1)."""

import importlib.util
import itertools
import threading
from pathlib import Path
from typing import Any
from unittest.mock import patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue_ac1", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def make(tmp_path: Path, ids: str) -> Any:
    """A queue under tmp_path with one quick task per letter of ``ids``."""
    q = tq.Queue(tmp_path / "q")
    for task_id in ids:
        text = f"---\nid: {task_id}\ndata_class: public\nminutes: 1\n---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def run(q: Any, workers: int, count: Any, runner: Any) -> None:
    """Run the supervisor with time and sleep faked, so it ends when the work does."""
    with (
        patch("time.monotonic", side_effect=itertools.count(1.0)),
        patch("time.sleep", return_value=None),
    ):
        tq.supervise(q, workers=workers, runner=runner, count=count)


def busy_runner(peaks: list[int], gate: threading.Event) -> Any:
    """A runner that records how many runs are executing at once, each held until ``gate``."""
    lock = threading.Lock()
    active = 0

    def runner(task: Any, base: str, queue: Any) -> Any:
        nonlocal active
        with lock:
            active += 1
            peaks.append(active)
        gate.wait(2)
        with lock:
            active -= 1
        return {"ok": True, "branch": "local/test"}

    return runner


def test_live_count_none_keeps_workers(tmp_path: Path) -> None:
    """Without a count hook the number given at start is kept and nothing is logged."""
    q = make(tmp_path, "")
    assert tq._live_count(q, 3, None) == 3
    log = q.root / "logs" / "supervisor.log"
    assert not log.exists() or "workers:" not in log.read_text()


def test_live_count_logs_a_change(tmp_path: Path) -> None:
    """A new value is used, shown to Brain and logged once as old -> new."""
    q = make(tmp_path, "")
    q.workers = 4
    assert tq._live_count(q, 4, lambda: 5) == 5
    assert q.workers == 5
    assert tq._live_count(q, 5, lambda: 5) == 5
    log = (q.root / "logs" / "supervisor.log").read_text()
    assert log.count("workers: 4 -> 5") == 1
    assert log.count("workers:") == 1


def test_raise_takes_effect_without_restart(tmp_path: Path) -> None:
    """Started at 1, the setting moves to 3: three runs execute together in the same supervisor."""
    q = make(tmp_path, "abc")
    peaks: list[int] = []
    gate = threading.Event()
    reads = itertools.count()

    def count() -> int:
        if next(reads) >= 3:
            gate.set()
        return 1 if next(reads) < 1 else 3

    run(q, 1, count, busy_runner(peaks, gate))
    assert max(peaks) == 3
    assert all(q.load(i)["state"] == "review" for i in "abc")


def test_lower_never_stops_running_tasks(tmp_path: Path) -> None:
    """Dropping from 3 to 1 lets the running tasks finish and then claims one at a time."""
    q = make(tmp_path, "abcde")
    starts: list[tuple[str, int]] = []
    lock = threading.Lock()
    released = threading.Event()
    lowered = threading.Event()

    def runner(task: Any, base: str, queue: Any) -> Any:
        with lock:
            starts.append(
                (task["id"], sum(1 for i in "abcde" if queue.load(i)["state"] == "running"))
            )
            if len(starts) == 3:
                lowered.set()
        released.wait(2)
        return {"ok": True, "branch": "local/test"}

    def count() -> int:
        if lowered.is_set():
            released.set()
            return 1
        return 3

    run(q, 3, count, runner)
    first = [n for _, n in starts[:3]]
    later = [n for _, n in starts[3:]]
    assert max(first) == 3
    assert later and all(n == 1 for n in later)
    assert all(q.load(i)["state"] == "review" for i in "abcde")


def test_worker_numbers_stay_unique(tmp_path: Path) -> None:
    """After a raise every running task still gets its own worker number."""
    q = make(tmp_path, "abcd")
    gate = threading.Event()
    reads = itertools.count()

    def count() -> int:
        if next(reads) >= 3:
            gate.set()
        return 4

    def runner(task: Any, base: str, queue: Any) -> Any:
        gate.wait(2)
        return {"ok": True, "branch": "local/test"}

    run(q, 2, count, runner)
    workers = [q.load(i)["worker"] for i in "abcd"]
    assert sorted(workers) == [1, 2, 3, 4]
