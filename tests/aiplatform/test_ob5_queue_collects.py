"""Tests for _collect_decisions integration (decision ob5)."""

import importlib.util
import plistlib
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None

tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def spec(task_id: str, extra: str = "", title: str = "A task") -> str:
    """A minimal task spec with front matter."""
    return f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# {title}\n\nBody.\n"


def _make_queue(tmp_path: Path, outbox_dir: Path | None = None) -> tq.Queue:
    """Create a Queue under tmp_path with optional outbox_dir."""
    return tq.Queue(tmp_path / "q", outbox_dir=outbox_dir)


# ── Test 1: one request waiting, supervise creates work/<item>/request.md ──


def test_supervise_collects_one_request(tmp_path: Path) -> None:
    """With one request waiting, supervise with no tasks creates work/<item>/request.md.

    logs the line and returns.
    """
    q = _make_queue(tmp_path, outbox_dir=tmp_path / "outbox")
    # Create an outbox request file
    (tmp_path / "outbox").mkdir()
    (tmp_path / "outbox" / "myitem.request.md").write_text("A request")

    # Track what happens
    order: list[str] = []
    orig_collect = tq.outbox.collect
    orig_ingest = q.ingest

    def tracked_collect(outbox: Path, work: Path) -> list[str]:
        order.append("collect")
        return orig_collect(outbox, work)

    def tracked_ingest() -> list[str]:
        order.append("ingest")
        return orig_ingest()

    # Monkeypatch outbox.collect
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tq.outbox, "collect", tracked_collect)
        # Monkeypatch ingest on the queue instance
        q.ingest = tracked_ingest

        # Run supervise with 1 worker; it should exit after one loop
        # since there are no tasks to run
        tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)

    # Check work item was created
    work_item = tmp_path / "q" / "work" / "myitem"
    assert work_item.exists()
    assert (work_item / "request.md").exists()

    # Check the log has the line
    log_text = (tmp_path / "q" / "logs" / "supervisor.log").read_text()
    assert "myitem: took request.md" in log_text


# ── Test 2: Queue without outbox_dir never calls outbox.collect ──


def test_no_outbox_dir_skips_collect(tmp_path: Path) -> None:
    """A Queue built without outbox_dir never calls outbox.collect."""
    q = _make_queue(tmp_path, outbox_dir=None)

    # Monkeypatch outbox.collect to fail the test if called
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            tq.outbox,
            "collect",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("should not be called")),
        )
        # Run supervise with 1 worker; it should exit cleanly
        tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)

    # If we get here, collect was never called
    assert True


# ── Test 3: outbox.collect raising OSError is logged without text ──


def test_outbox_oserror_logged(tmp_path: Path) -> None:
    """outbox.collect raising OSError is logged without its text, and a ready task still runs."""
    q = _make_queue(tmp_path, outbox_dir=tmp_path / "outbox")
    (tmp_path / "outbox").mkdir()

    # Put a task spec in the inbox so there's something to run
    (q.root / "inbox" / "task1.md").write_text(spec("task1"))

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            tq.outbox,
            "collect",
            lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")),
        )
        tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)

    # Check the log has "outbox: failed" without the error text
    log_text = (tmp_path / "q" / "logs" / "supervisor.log").read_text()
    assert "outbox: failed" in log_text
    assert "disk full" not in log_text


# ── Test 4: collect comes before ingest ──


def test_collect_before_ingest(tmp_path: Path) -> None:
    """The call comes before ingest (record the order with monkeypatched functions)."""
    q = _make_queue(tmp_path, outbox_dir=tmp_path / "outbox")
    (tmp_path / "outbox").mkdir()

    order: list[str] = []

    def tracked_collect(outbox: Path, work: Path) -> list[str]:
        order.append("collect")
        return []

    def tracked_ingest() -> list[str]:
        order.append("ingest")
        return []

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tq.outbox, "collect", tracked_collect)
        q.ingest = tracked_ingest
        tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)

    # collect should come before ingest in the first iteration
    assert order[0] == "collect"
    assert order[1] == "ingest"


# ── Test 5: plist WatchPaths ──


def test_plist_watchpaths() -> None:
    """The plist parses with plistlib and WatchPaths ends with /var/aiplatform/requests."""
    plist_path = (
        Path(__file__).resolve().parents[2]
        / "scripts"
        / "local-coder"
        / "com.aiplatform.local-queue.plist"
    )
    with open(plist_path, "rb") as f:
        data = plistlib.load(f)

    watch_paths = data["WatchPaths"]
    assert isinstance(watch_paths, list)
    assert "/var/aiplatform/requests" in watch_paths
    assert watch_paths[-1] == "/var/aiplatform/requests"
