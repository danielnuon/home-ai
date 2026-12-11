"""Tests for ImageQueue.next_queued and ImageQueue.start."""

import sqlite3

import pytest

from aiplatform.inference.image_jobs import ImageError, ImageQueue, ImageRequest, parse_request

ARGS = {"prompt": "a lighthouse", "workspace": "personal", "data_class": "internal"}


@pytest.fixture
def queue() -> ImageQueue:
    """A queue whose clock ticks 1, 2, 3, ... on each read."""
    ticks = iter(range(1, 10_000))
    return ImageQueue(sqlite3.connect(":memory:", isolation_level=None), lambda: next(ticks))


def request(seed: int) -> ImageRequest:
    """A checked request with this seed."""
    return parse_request({**ARGS, "seed": seed}, "aitools")


def test_empty_queue_next_queued_is_none(queue: ImageQueue) -> None:
    """Empty queue: next_queued() is None."""
    assert queue.next_queued() is None


def test_two_jobs_returns_first(queue: ImageQueue) -> None:
    """Two jobs: next_queued() returns the first id and its request (seed 1)."""
    id1 = queue.enqueue(request(1))
    queue.enqueue(request(2))
    result = queue.next_queued()
    assert result is not None
    job_id, req = result
    assert job_id == id1
    assert req.seed == 1


def test_after_start_returns_second(queue: ImageQueue) -> None:
    """After start(first), next_queued() returns the second."""
    id1 = queue.enqueue(request(1))
    id2 = queue.enqueue(request(2))
    queue.start(id1)
    result = queue.next_queued()
    assert result is not None
    job_id, req = result
    assert job_id == id2
    assert req.seed == 2


def test_start_sets_status_running_and_started(queue: ImageQueue) -> None:
    """Start sets status running and a non-null started."""
    id1 = queue.enqueue(request(1))
    queue.start(id1)
    row = queue.conn.execute(
        "SELECT status, started FROM image_jobs WHERE id = ?", (id1,)
    ).fetchone()
    assert row["status"] == "running"
    assert row["started"] is not None


def test_start_twice_raises_image_error(queue: ImageQueue) -> None:
    """Start twice on one id raises ImageError the second time."""
    id1 = queue.enqueue(request(1))
    queue.start(id1)
    with pytest.raises(ImageError, match="no queued job has that id"):
        queue.start(id1)


def test_start_missing_id_raises(queue: ImageQueue) -> None:
    """start("img_missing") raises ImageError."""
    with pytest.raises(ImageError, match="no queued job has that id"):
        queue.start("img_missing")


def test_cancelled_job_skipped_by_next_queued(queue: ImageQueue) -> None:
    """A job whose status was set to cancelled with a direct UPDATE is skipped by next_queued."""
    id1 = queue.enqueue(request(1))
    id2 = queue.enqueue(request(2))
    queue.conn.execute("UPDATE image_jobs SET status = 'cancelled' WHERE id = ?", (id1,))
    result = queue.next_queued()
    assert result is not None
    job_id, req = result
    assert job_id == id2
    assert req.seed == 2


def test_start_sql_injection_raises(queue: ImageQueue) -> None:
    """start("x' OR '1'='1") raises ImageError and both jobs stay queued."""
    queue.enqueue(request(1))
    queue.enqueue(request(2))
    with pytest.raises(ImageError, match="no queued job has that id"):
        queue.start("x' OR '1'='1")
    rows = queue.conn.execute("SELECT id, status FROM image_jobs ORDER BY id").fetchall()
    assert len(rows) == 2
    assert rows[0]["status"] == "queued"
    assert rows[1]["status"] == "queued"
