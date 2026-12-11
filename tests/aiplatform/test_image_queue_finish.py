"""Tests for ImageQueue.finish and ImageQueue.cancel."""

import sqlite3

import pytest

from aiplatform.inference.image_jobs import ImageError, ImageQueue, parse_request

ARGS = {"prompt": "a lighthouse", "workspace": "personal", "data_class": "internal"}


@pytest.fixture
def queue() -> ImageQueue:
    """A queue whose clock ticks 1, 2, 3, ... on each read."""
    ticks = iter(range(1, 10_000))
    return ImageQueue(sqlite3.connect(":memory:", isolation_level=None), lambda: next(ticks))


def row(queue: ImageQueue, job_id: str) -> sqlite3.Row:
    """One job's row."""
    return queue.conn.execute("SELECT * FROM image_jobs WHERE id = ?", (job_id,)).fetchone()


def test_finish_done(queue: ImageQueue) -> None:
    """Finish a running job to done with output_path and empty error."""
    job = queue.enqueue(parse_request(ARGS, "aitools"))
    queue.start(job)
    queue.finish(job, "done", output_path="/m/a.png", error="")
    r = row(queue, job)
    assert r["status"] == "done"
    assert r["output_path"] == "/m/a.png"
    assert r["error"] is None
    assert r["finished"] is not None


def test_finish_failed(queue: ImageQueue) -> None:
    """finish(job, 'failed', output_path='', error='boom') sets output_path None, error 'boom'."""
    job = queue.enqueue(parse_request(ARGS, "aitools"))
    queue.start(job)
    queue.finish(job, "failed", output_path="", error="boom")
    r = row(queue, job)
    assert r["status"] == "failed"
    assert r["output_path"] is None
    assert r["error"] == "boom"


def test_finish_second_raises(queue: ImageQueue) -> None:
    """A second finish raises ImageError and the row is unchanged."""
    job = queue.enqueue(parse_request(ARGS, "aitools"))
    queue.start(job)
    queue.finish(job, "done", output_path="/m/a.png", error="")
    with pytest.raises(ImageError):
        queue.finish(job, "done", output_path="/m/b.png", error="")
    r = row(queue, job)
    assert r["status"] == "done"
    assert r["output_path"] == "/m/a.png"


def test_finish_queued_raises(queue: ImageQueue) -> None:
    """Finish on a still-queued job raises ImageError and it stays queued."""
    job = queue.enqueue(parse_request(ARGS, "aitools"))
    with pytest.raises(ImageError):
        queue.finish(job, "done", output_path="/m/a.png", error="")
    r = row(queue, job)
    assert r["status"] == "queued"


def test_finish_bad_status(queue: ImageQueue) -> None:
    """status='cancelled' and status='running' raise ImageError; row unchanged."""
    job = queue.enqueue(parse_request(ARGS, "aitools"))
    queue.start(job)
    for bad_status in ("cancelled", "running"):
        with pytest.raises(ImageError):
            queue.finish(job, bad_status, output_path="", error="")
    r = row(queue, job)
    assert r["status"] == "running"


def test_cancel_queued(queue: ImageQueue) -> None:
    """Cancel a queued job returns True; status cancelled; next_queued() is then None."""
    job = queue.enqueue(parse_request(ARGS, "aitools"))
    assert queue.cancel(job) is True
    r = row(queue, job)
    assert r["status"] == "cancelled"
    assert queue.next_queued() is None


def test_cancel_running(queue: ImageQueue) -> None:
    """Cancel a running job returns False and it stays running."""
    job = queue.enqueue(parse_request(ARGS, "aitools"))
    queue.start(job)
    assert queue.cancel(job) is False
    r = row(queue, job)
    assert r["status"] == "running"


def test_cancel_missing(queue: ImageQueue) -> None:
    """cancel('img_missing') returns False."""
    assert queue.cancel("img_missing") is False


def test_cancel_sql_injection(queue: ImageQueue) -> None:
    """Cancel with a SQL injection string returns False and the job stays queued."""
    job = queue.enqueue(parse_request(ARGS, "aitools"))
    assert queue.cancel("x' OR '1'='1") is False
    r = row(queue, job)
    assert r["status"] == "queued"
