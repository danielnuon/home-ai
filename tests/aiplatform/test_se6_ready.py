"""Tests that a seeded review reaches the normal dispatcher."""

import datetime
import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import seeded_review
import task_queue as tq


def _make_seed(
    seed_id: str = "bug-1",
    path: str = "src/bug.py",
    diff: str = "diff --git a/src/bug.py b/src/bug.py\n",
    hide: tuple[str, ...] = ("tests/test_bug.py",),
) -> seeded_review.Seed:
    """A minimal seed for testing."""
    return seeded_review.Seed(id=seed_id, path=path, hide=hide, diff=diff)


def _make_change(
    base: str = "a" * 40,
    head: str = "b" * 40,
    lines: tuple[int, ...] = (1, 2, 3),
) -> seeded_review.Change:
    """A minimal change for testing."""
    return seeded_review.Change(base=base, head=head, lines=lines)


def _queue(tmp_path: Path) -> tq.Queue:
    """A queue under tmp_path / q with a finished task ``a``."""
    q = tq.Queue(tmp_path / "q")
    text = "---\nid: a\ndata_class: public\n---\n# A task\n\nBody.\n"
    (q.root / "inbox" / "a.md").write_text(text)
    q.ingest()
    q.save(q.load("a") | {"state": "review", "branch": "local/a", "sha": "c" * 40}, "review")
    return q


def _make_review(tmp_path: Path) -> tuple[tq.Queue, str, seeded_review.Seed, seeded_review.Change]:
    """A seeded review task queued via add_seed_review, with stubbed build."""
    q = _queue(tmp_path)
    seed = _make_seed()
    change = _make_change()
    day = datetime.date(2026, 1, 15)
    task_id = seeded_review.task_id(day, 1)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        assert s.id == seed.id
        assert ref == "origin/main"
        return change

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review(task_id, seed, "qwen3.6-27b", day)

    return q, task_id, seed, change


def test_review_eligible(tmp_path: Path) -> None:
    """Exactly the review id is returned by Queue.eligible."""
    q, task_id, _seed, _change = _make_review(tmp_path)
    rid = tq.review_job.review_id(task_id)
    eligible = q.eligible()
    assert [t["id"] for t in eligible] == [rid]


def test_review_claimed_running(tmp_path: Path) -> None:
    """Claiming the review task marks it running."""
    q, task_id, _seed, _change = _make_review(tmp_path)
    rid = tq.review_job.review_id(task_id)
    task = q.load(rid)
    claimed = q.claim(task)
    assert claimed["state"] == "running"


def test_review_has_job_review(tmp_path: Path) -> None:
    """The review task has job=review."""
    q, task_id, _seed, _change = _make_review(tmp_path)
    rid = tq.review_job.review_id(task_id)
    task = q.load(rid)
    assert task["job"] == "review"


def test_review_model(tmp_path: Path) -> None:
    """The review task stores the model name."""
    q, task_id, _seed, _change = _make_review(tmp_path)
    rid = tq.review_job.review_id(task_id)
    task = q.load(rid)
    assert task["review_model"] == "qwen3.6-27b"


def test_review_sha(tmp_path: Path) -> None:
    """The review task stores the synthetic head commit."""
    q, task_id, _seed, change = _make_review(tmp_path)
    rid = tq.review_job.review_id(task_id)
    task = q.load(rid)
    assert task["review_sha"] == change.head


def test_review_base(tmp_path: Path) -> None:
    """The review task stores the synthetic base commit."""
    q, task_id, _seed, change = _make_review(tmp_path)
    rid = tq.review_job.review_id(task_id)
    task = q.load(rid)
    assert task["review_base"] == change.base


def test_review_not_a_dependency(tmp_path: Path) -> None:
    """The synthetic reviewed id is not a dependency that prevents dispatch."""
    q, task_id, _seed, _change = _make_review(tmp_path)
    rid = tq.review_job.review_id(task_id)
    task = q.load(rid)
    assert task["depends_on"] == []


def test_review_event_in_events_jsonl(tmp_path: Path) -> None:
    """The queued event for the review is recorded in events.jsonl."""
    q, task_id, _seed, _change = _make_review(tmp_path)
    rid = tq.review_job.review_id(task_id)
    events_file = q.root / "events.jsonl"
    assert events_file.exists()
    events = [json.loads(line) for line in events_file.read_text().strip().splitlines()]
    queued_events = [e for e in events if e.get("id") == rid and e.get("event") == "queued"]
    assert len(queued_events) >= 1
    evt = queued_events[0]
    assert evt["id"] == rid
    assert evt["event"] == "queued"
