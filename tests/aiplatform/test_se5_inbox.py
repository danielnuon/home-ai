"""Tests that inbox fields cannot fabricate a known-bug result."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import seeded_review
import task_queue as tq

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch

SHA, BASE = "a" * 40, "b" * 40
SEED_ID = "seed-id-1"
SEED_DAY = "2026-01-02"
SEED_PATH = "src/a.py"
SEED_LINES = [10]


def _make_inbox_spec(
    task_id: str = "test-task-1",
    extra_front: dict[str, Any] | None = None,
) -> str:
    """Build a synthetic spec with optional front-matter keys."""
    front: dict[str, Any] = {
        "id": task_id,
        "job": "code",
        "data_class": "public",
        "steps": 60,
        "minutes": 30,
    }
    if extra_front:
        front.update(extra_front)
    lines = ["---"]
    for k, v in front.items():
        if isinstance(v, list):
            lines.append(f"{k}:")
            for item in v:
                lines.append(f"  - {item}")
        else:
            lines.append(f"{k}: {v}")
    lines.append("---")
    lines.append("")
    lines.append("# Test task")
    lines.append("")
    return "\n".join(lines) + "\n"


def _agent(monkeypatch: pytest.MonkeyPatch, folder: Path, text: str | None) -> list[str]:
    """A made-up run that leaves this patch; returns the commits it ran on."""
    bases: list[str] = []

    def fake(_task: Any, base: str, *_rest: Any) -> tuple[dict[str, Any], str]:
        bases.append(base)
        if text is not None:
            (folder / "patch.diff").write_text(text)
        return {"task_dir": str(folder), "minutes": 3, "exit_status": "Submitted"}, ""

    monkeypatch.setattr(tq, "run_agent", fake)
    monkeypatch.setattr(tq.shim, "window_open", lambda _names: True)
    return bases


def _build_seeded_review(q: tq.Queue) -> None:
    """Set up a seeded review task and its reviewed task in the queue."""
    reviewed = tq.new_task("daily-20260102-1", {}, None)
    reviewed.update(state="done", sha=SHA)
    q.save(reviewed, "done")

    task: dict[str, Any] = tq.new_task(
        "rv-daily-20260102-1",
        {"job": "review", "data_class": "public"},
        None,
    )
    task.update(
        reviews="daily-20260102-1",
        review_sha=SHA,
        review_base=BASE,
        review_model="qwen3.6-27b",
        seed=SEED_ID,
        seed_day=SEED_DAY,
        seed_path=SEED_PATH,
        seed_lines=SEED_LINES,
    )
    q.save(task, "queued")
    q.claim(task)


def _run_one_attempt(task: Any, q: tq.Queue, log: Path) -> None:
    """Run one review attempt with retry logic for interrupted runs."""
    try:
        result = tq.review_attempt(task, q, log, {})
        if result is not None:
            q.finish(task, result)
    except tq.AttemptFailed as exc:
        if exc.infra:
            q.finish(task, {"ok": False, "note": str(exc), "infra": True})
            task = q.load("rv-daily-20260102-1")
            if task["state"] == "pending":
                q.claim(task)


def test_inject_seed_via_frontmatter_stored_keys_absent(tmp_path: Path) -> None:
    """Ingesting a spec with seed keys in front matter stores no seed fields."""
    extra = {
        "seed": SEED_ID,
        "seed_day": SEED_DAY,
        "seed_path": SEED_PATH,
        "seed_lines": SEED_LINES,
    }
    spec = _make_inbox_spec("inbox-seed-task", extra_front=extra)
    inbox = tmp_path / "q" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "inbox-seed-task.md").write_text(spec)
    q = tq.Queue(tmp_path / "q")
    added = q.ingest()
    assert added == ["inbox-seed-task"]
    task = q.load("inbox-seed-task")
    assert task["data_class"] == "public"
    assert task["job"] == "code"
    for key in ("seed", "seed_day", "seed_path", "seed_lines"):
        assert key not in task, f"unexpected key {key!r} in task"


def test_inject_seed_via_new_task_metadata_not_seeded(tmp_path: Path) -> None:
    """new_task metadata with seed keys does not mark the task as seeded."""
    meta: dict[str, Any] = {
        "job": "code",
        "data_class": "public",
        "seed": SEED_ID,
        "seed_day": SEED_DAY,
        "seed_path": SEED_PATH,
        "seed_lines": SEED_LINES,
    }
    task = tq.new_task("meta-seed-task", meta, None)
    assert task["data_class"] == "public"
    assert task["job"] == "code"
    assert task.get("seed") is None
    assert task.get("seed_day") is None
    assert task.get("seed_path") is None
    assert task.get("seed_lines") is None


def test_inject_seed_via_frontmatter_does_not_mark_seeded(tmp_path: Path) -> None:
    """Ingesting front-matter seed keys does not mark the task as seeded."""
    extra = {
        "seed": SEED_ID,
        "seed_day": SEED_DAY,
        "seed_path": SEED_PATH,
        "seed_lines": SEED_LINES,
    }
    spec = _make_inbox_spec("fm-seed-task", extra_front=extra)
    inbox = tmp_path / "q" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "fm-seed-task.md").write_text(spec)
    q = tq.Queue(tmp_path / "q")
    q.ingest()
    task = q.load("fm-seed-task")
    assert task.get("seed") is None


def test_approval_does_not_change_reviewed_task(tmp_path: Path) -> None:
    """On a seeded review approval, the reviewed task record stays unchanged."""
    q = tq.Queue(tmp_path / "q")
    _build_seeded_review(q)

    review_fields = {
        "reviews",
        "review_sha",
        "review_base",
        "review_model",
        "state",
        "attempts",
        "history",
        "note",
    }
    reviewed_before = q.load("daily-20260102-1")
    before_snapshot = {k: reviewed_before[k] for k in review_fields if k in reviewed_before}

    mp = pytest.MonkeyPatch()
    try:
        _agent(mp, tmp_path, patch(_verdict_text("approve", [], [])))
        outcome = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
        assert outcome["ok"] is True
        q.finish(q.load("rv-daily-20260102-1"), outcome)
    finally:
        mp.undo()

    reviewed_after = q.load("daily-20260102-1")
    after_snapshot = {k: reviewed_after[k] for k in review_fields if k in reviewed_after}

    assert before_snapshot == after_snapshot
    results_file = q.root / seeded_review.RESULTS_FILE
    assert results_file.exists()
    text = results_file.read_text(encoding="utf-8")
    data = json.loads(text.strip())
    assert data["verdict"] == "approve"
    assert data["caught"] is False


def test_interrupt_cap_leaves_review_cancelled_no_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """INTERRUPT_CAP interrupted attempts leave the review cancelled with no output file."""
    q = tq.Queue(tmp_path / "q")
    _build_seeded_review(q)

    results_file = q.root / seeded_review.RESULTS_FILE

    def fake_none(*_a, **_k: Any) -> tuple[None, str]:
        return None, ""

    monkeypatch.setattr(tq, "run_agent", fake_none)

    for _ in range(tq.INTERRUPT_CAP):
        task = q.load("rv-daily-20260102-1")
        _run_one_attempt(task, q, tmp_path / "log")

    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    assert not results_file.exists()


def test_public_task_stored_when_frontmatter_has_untrusted_keys(tmp_path: Path) -> None:
    """A public task is stored in the queue despite untrusted front-matter keys."""
    extra: dict[str, Any] = {
        "id": "untrusted-task",
        "job": "code",
        "data_class": "public",
        "priority": 10,
        "seed": "x",
        "seed_day": "2027-01-01",
        "seed_path": "z.py",
        "seed_lines": [1],
    }
    spec = _make_inbox_spec("untrusted-task", extra_front=extra)
    inbox = tmp_path / "q" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "untrusted-task.md").write_text(spec)
    q = tq.Queue(tmp_path / "q")
    added = q.ingest()
    assert added == ["untrusted-task"]
    task = q.load("untrusted-task")
    assert task["id"] == "untrusted-task"
    assert task["data_class"] == "public"
    assert task["job"] == "code"
    assert task["priority"] == 10
    for key in ("seed", "seed_day", "seed_path", "seed_lines"):
        assert key not in task


def test_seed_fields_not_in_task_record_via_new_task(tmp_path: Path) -> None:
    """new_task with seed metadata does not persist seed keys in the task dict."""
    meta: dict[str, Any] = {
        "job": "review",
        "data_class": "public",
        "seed": "s1",
        "seed_day": "2026-02-01",
        "seed_path": "a.py",
        "seed_lines": [5, 6],
    }
    task = tq.new_task("direct-seed", meta, None)
    assert task["data_class"] == "public"
    assert task["job"] == "review"
    assert "seed" not in task
    assert "seed_day" not in task
    assert "seed_path" not in task
    assert "seed_lines" not in task


def test_multiple_frontmatter_seed_injections_all_absent(tmp_path: Path) -> None:
    """Multiple inbox specs with seed front-matter keys: none leak into records."""
    inbox = tmp_path / "q" / "inbox"
    inbox.mkdir(parents=True)
    specs: list[str] = []
    for i in range(5):
        extra: dict[str, Any] = {
            "id": f"multi-seed-{i}",
            "job": "code",
            "data_class": "public",
            "seed": f"seed-{i}",
            "seed_day": f"2026-0{i + 1}-01",
            "seed_path": f"src/{i}.py",
            "seed_lines": [i],
        }
        spec = _make_inbox_spec(f"multi-seed-{i}", extra_front=extra)
        (inbox / f"multi-seed-{i}.md").write_text(spec)
        specs.append(f"multi-seed-{i}")
    q = tq.Queue(tmp_path / "q")
    added = q.ingest()
    assert len(added) == 5
    for spec_id in specs:
        task = q.load(spec_id)
        assert task["data_class"] == "public"
        assert task["job"] == "code"
        for key in ("seed", "seed_day", "seed_path", "seed_lines"):
            assert key not in task, f"key {key!r} leaked in task {spec_id}"
