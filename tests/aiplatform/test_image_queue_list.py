"""Tests for ImageQueue.requeue_running and ImageQueue.jobs."""

import sqlite3

import pytest

from aiplatform.inference.image_jobs import ImageQueue, parse_request

ARGS = {"prompt": "a secret lighthouse", "workspace": "personal", "data_class": "internal"}


@pytest.fixture
def queue() -> ImageQueue:
    """A queue whose clock ticks 1, 2, 3, ... on each read."""
    ticks = iter(range(1, 10_000))
    return ImageQueue(sqlite3.connect(":memory:", isolation_level=None), lambda: next(ticks))


def test_requeue_running_no_running(queue: ImageQueue) -> None:
    """requeue_running() with no running job returns 0."""
    assert queue.requeue_running() == 0


def test_requeue_running_two_running_one_done(queue: ImageQueue) -> None:
    """Two running, one done: returns 2; both queued with started None; done stays done."""
    id1 = queue.enqueue(parse_request(ARGS, "aitools"))
    id2 = queue.enqueue(parse_request(ARGS, "aitools"))
    id3 = queue.enqueue(parse_request(ARGS, "aitools"))
    queue.start(id1)
    queue.start(id2)
    queue.start(id3)
    queue.finish(id3, "done", output_path="/tmp/out3.png", error="")
    assert queue.requeue_running() == 2
    row1 = queue.conn.execute(
        "SELECT status, started FROM image_jobs WHERE id = ?", (id1,)
    ).fetchone()
    assert row1["status"] == "queued"
    assert row1["started"] is None
    row2 = queue.conn.execute(
        "SELECT status, started FROM image_jobs WHERE id = ?", (id2,)
    ).fetchone()
    assert row2["status"] == "queued"
    assert row2["started"] is None
    row3 = queue.conn.execute(
        "SELECT status, started FROM image_jobs WHERE id = ?", (id3,)
    ).fetchone()
    assert row3["status"] == "done"


def test_requeue_next_queued_returns_older(queue: ImageQueue) -> None:
    """After requeue, next_queued() returns the older of the two."""
    id1 = queue.enqueue(parse_request(ARGS, "aitools"))
    id2 = queue.enqueue(parse_request(ARGS, "aitools"))
    queue.start(id1)
    queue.start(id2)
    queue.requeue_running()
    result = queue.next_queued()
    assert result is not None
    assert result[0] == id1


def test_jobs_lists_newest_first(queue: ImageQueue) -> None:
    """jobs() lists newest first."""
    id1 = queue.enqueue(parse_request(ARGS, "aitools"))
    id2 = queue.enqueue(parse_request(ARGS, "aitools"))
    id3 = queue.enqueue(parse_request(ARGS, "aitools"))
    items = queue.jobs()
    assert len(items) == 3
    assert items[0]["id"] == id3
    assert items[1]["id"] == id2
    assert items[2]["id"] == id1


def test_jobs_keys_and_no_prompt(queue: ImageQueue) -> None:
    """Each item has exactly the 11 keys, and the prompt appears in no value."""
    queue.enqueue(parse_request(ARGS, "aitools"))
    items = queue.jobs()
    expected_keys = {
        "id",
        "status",
        "width",
        "height",
        "workspace",
        "requested_by",
        "output_path",
        "error",
        "created",
        "started",
        "finished",
    }
    for item in items:
        assert set(item.keys()) == expected_keys
        assert "a secret lighthouse" not in repr(item)


def test_jobs_limit_clamping(queue: ImageQueue) -> None:
    """jobs(limit=2) returns 2 of 3; jobs(limit=0) returns 1; jobs(limit=10_000) returns all."""
    queue.enqueue(parse_request(ARGS, "aitools"))
    queue.enqueue(parse_request(ARGS, "aitools"))
    queue.enqueue(parse_request(ARGS, "aitools"))
    assert len(queue.jobs(limit=2)) == 2
    assert len(queue.jobs(limit=0)) == 1
    assert len(queue.jobs(limit=10_000)) == 3


def test_jobs_done_output_path_and_failed_error(queue: ImageQueue) -> None:
    """A done job's item carries its output_path; a failed one its error."""
    id1 = queue.enqueue(parse_request(ARGS, "aitools"))
    id2 = queue.enqueue(parse_request(ARGS, "aitools"))
    queue.start(id1)
    queue.start(id2)
    queue.finish(id1, "done", output_path="/tmp/done.png", error="")
    queue.finish(id2, "failed", output_path="", error="something broke")
    items = queue.jobs()
    done_item = next(i for i in items if i["id"] == id1)
    failed_item = next(i for i in items if i["id"] == id2)
    assert done_item["output_path"] == "/tmp/done.png"
    assert failed_item["error"] == "something broke"


def test_jobs_empty_queue(queue: ImageQueue) -> None:
    """Empty queue: jobs() is []."""
    assert queue.jobs() == []
