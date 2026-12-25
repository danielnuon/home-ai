"""Tests for queue metrics (metrics.jsonl) writing."""

import importlib.util
import json
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None


tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def spec(task_id: str, extra: str = "", title: str = "A task") -> str:
    """A minimal task spec with front matter."""
    return f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# {title}\n\nBody.\n"


def queue_with(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with these inbox specs (file stem -> text), ingested."""
    q = tq.Queue(tmp_path / "q")
    for stem, text in specs.items():
        (q.root / "inbox" / f"{stem}.md").write_text(text)
    q.ingest()
    return q


def _read_metrics(q: Any) -> list[dict]:
    """Read and parse all lines from metrics.jsonl."""
    path = q.root / "metrics.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_successful_outcome_writes_review_line(tmp_path: Path) -> None:
    """Test 1: successful outcome writes one line with result 'review'."""
    q = queue_with(
        tmp_path,
        a=spec("a", "persona: po-9-ledger\njob: draft\ndata_class: restricted\n"),
    )
    t = q.claim(q.load("a"))
    q.finish(
        t,
        {
            "ok": True,
            "branch": "local/a",
            "note": "n",
            "steps": 12,
            "minutes": 3.5,
            "exit_status": "Submitted",
        },
    )
    lines = _read_metrics(q)
    assert len(lines) == 1
    m = lines[0]
    assert m["result"] == "review"
    assert m["persona"] == "po-9-ledger"
    assert m["data_class"] == "restricted"
    assert m["attempt"] == 1
    assert m["steps"] == 12
    assert m["minutes"] == 3.5
    assert m["exit_status"] == "Submitted"
    assert m["id"] == "a"
    assert m["job"] == "draft"


def test_infra_outcome_gives_result_infra(tmp_path: Path) -> None:
    """Test 2: infra outcome gives result 'infra'."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.claim(q.load("a"))
    q.finish(t, {"ok": False, "infra": True, "note": "x"})
    lines = _read_metrics(q)
    assert len(lines) == 1
    assert lines[0]["result"] == "infra"


def test_failed_outcome_gives_result_failed(tmp_path: Path) -> None:
    """Test 3: failed outcome gives result 'failed'; steps, minutes, exit_status are None."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.claim(q.load("a"))
    q.finish(t, {"ok": False, "note": "x"})
    lines = _read_metrics(q)
    assert len(lines) == 1
    assert lines[0]["result"] == "failed"
    assert lines[0]["steps"] is None
    assert lines[0]["minutes"] is None
    assert lines[0]["exit_status"] is None


def test_two_attempts_write_two_lines(tmp_path: Path) -> None:
    """Test 4: two attempts give two lines, attempts 1 and 2."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.claim(q.load("a"))
    q.finish(t, {"ok": False, "note": "fail"})
    t = q.claim(q.load("a"))
    q.finish(t, {"ok": True, "branch": "local/a", "note": "ok"})
    lines = _read_metrics(q)
    assert len(lines) == 2
    assert lines[0]["attempt"] == 1
    assert lines[1]["attempt"] == 2


def test_wall_s_is_float_after_normal_claim(tmp_path: Path) -> None:
    """Test 5: wall_s is a float >= 0 after a normal claim."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.claim(q.load("a"))
    q.finish(t, {"ok": True, "branch": "local/a", "note": "ok"})
    lines = _read_metrics(q)
    assert len(lines) == 1
    assert isinstance(lines[0]["wall_s"], float)
    assert lines[0]["wall_s"] >= 0


def test_wall_s_none_when_started_removed(tmp_path: Path) -> None:
    """Test 6: a task whose started was removed gives wall_s None."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.claim(q.load("a"))
    t.pop("started")
    q.finish(t, {"ok": True, "branch": "local/a", "note": "ok"})
    lines = _read_metrics(q)
    assert len(lines) == 1
    assert lines[0]["wall_s"] is None


def test_no_persona_or_data_class_defaults(tmp_path: Path) -> None:
    """Test 7: a spec without persona or data_class gives persona '' and data_class 'public'."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.claim(q.load("a"))
    q.finish(t, {"ok": True, "branch": "local/a", "note": "ok"})
    lines = _read_metrics(q)
    assert len(lines) == 1
    assert lines[0]["persona"] == ""
    assert lines[0]["data_class"] == "public"


def test_metrics_jsonl_is_directory_no_exception(tmp_path: Path) -> None:
    """Test 8: when metrics.jsonl is a directory, finish still completes."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.claim(q.load("a"))
    (q.root / "metrics.jsonl").mkdir()
    q.finish(t, {"ok": True, "branch": "local/a", "note": "ok"})
    # Task state should be updated
    t = q.load("a")
    assert t["state"] == "review"


def test_bad_or_naive_started_gives_no_wall_time(tmp_path: Path) -> None:
    """A hand-edited start time (bad text, no time zone, not a string) never stops finish."""
    for bad in ("yesterday", "2026-12-17T01:00:00", 12):
        q = queue_with(tmp_path / str(bad), a=spec("a"))
        t = q.claim(q.load("a"))
        t["started"] = bad
        q.finish(t, {"ok": False, "note": "x"})
        assert _read_metrics(q)[-1]["wall_s"] is None
        assert q.load("a")["state"] != "running"


def test_task_file_from_before_metrics_gets_defaults(tmp_path: Path) -> None:
    """A task saved before persona and data_class existed still writes defaults."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.claim(q.load("a"))
    del t["persona"], t["data_class"]
    q.finish(t, {"ok": False, "note": "x"})
    m = _read_metrics(q)[0]
    assert (m["persona"], m["data_class"]) == ("", "public")


def test_job_persona_and_class_reach_the_export(tmp_path: Path) -> None:
    """The Jobs page contract: job kind, persona and class are exported per task."""
    q = queue_with(
        tmp_path,
        a=spec("a", "job: draft\npersona: po-9-ledger\n"),
        b=spec("b"),
        c=spec("c", "job: draft\npersona: po-9-ledger\ndata_class: internal\n"),
    )
    by_id = {t["id"]: t for t in q.tasks()}
    hide = tq.hiding(q.root, q.tasks())
    a = tq.export_task(q.load("a"), by_id, q, hide)
    b = tq.export_task(q.load("b"), by_id, q, hide)
    assert (a["job"], a["persona"], a["data_class"]) == ("draft", "po-9-ledger", "public")
    assert (b["job"], b["persona"], b["data_class"]) == ("code", None, "public")
    c = next(t for t in tq.export_view(q, q.tasks(), by_id, {})["tasks"] if t["title"] != "A task")
    assert (c["job"], c["persona"], c["data_class"]) == ("draft", None, "restricted")


def test_unknown_job_or_class_is_marked_unknown(tmp_path: Path) -> None:
    """A misspelled job or class is never silently read as code or public."""
    q = queue_with(tmp_path, a=spec("a", "job: deploy\ndata_class: secret\n"))
    task = q.load("a")
    assert (task["job"], task["data_class"]) == ("unknown", "unknown")
    export = tq.export_task(task, {"a": task}, q, tq.hiding(q.root, [task]))
    assert (export["job"], export["data_class"]) == ("unknown", "restricted")


def test_retry_after_step_limit_gets_more_steps(tmp_path: Path) -> None:
    """A retry after LimitsExceeded runs with 1.5x steps and minutes, capped; others unchanged."""
    q = queue_with(tmp_path, a=spec("a", "steps: 100\nminutes: 40\n"))
    t = q.claim(q.load("a"))
    assert tq.attempt_limits(t) == (100, 40)
    q.finish(t, {"ok": False, "note": "x", "exit_status": "LimitsExceeded"})
    assert tq.attempt_limits(q.load("a")) == (150, 60)
    q2 = queue_with(tmp_path / "b", b=spec("b", "steps: 180\nminutes: 80\n"))
    t2 = q2.claim(q2.load("b"))
    q2.finish(t2, {"ok": False, "note": "x", "exit_status": "LimitsExceeded"})
    assert tq.attempt_limits(q2.load("b")) == (200, 90)
    q3 = queue_with(tmp_path / "c", c=spec("c", "steps: 100\nminutes: 40\n"))
    t3 = q3.claim(q3.load("c"))
    q3.finish(t3, {"ok": False, "note": "x", "exit_status": "Submitted"})
    assert tq.attempt_limits(q3.load("c")) == (100, 40)
