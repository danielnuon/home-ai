"""Tests for ImageQueue.library, delete, restore, expired and forget."""

import sqlite3

from aiplatform.inference.image_jobs import (
    KEEP_DELETED_S,
    WEEK_S,
    ImageQueue,
    parse_request,
)

ARGS = {"prompt": "a lighthouse at dusk", "workspace": "personal", "data_class": "internal"}


def _make_queue(now: float = 1_000_000.0):
    """A queue with a settable clock."""
    clock_list = [now]

    def clock():
        return clock_list[0]

    queue = ImageQueue(
        sqlite3.connect(":memory:", isolation_level=None),
        clock,
    )
    return queue, clock_list


def _enqueue(queue: ImageQueue, **changes) -> str:
    """Enqueue a request and return its id."""
    args = {**ARGS}
    for k, v in changes.items():
        if v is not None:
            args[k] = v
        else:
            args.pop(k, None)
    return queue.enqueue(parse_request(args, "aitools"))


def _start(queue: ImageQueue, job_id: str) -> None:
    """Mark a job as running."""
    queue.start(job_id)


def _finish(queue: ImageQueue, job_id: str, status: str = "done", **extra) -> None:
    """Mark a job as finished (starting it first if queued)."""
    current = queue.conn.execute(
        "SELECT status FROM image_jobs WHERE id = ?", (job_id,)
    ).fetchone()["status"]
    if current == "queued":
        queue.start(job_id)
    queue.finish(job_id, status, output_path="/tmp/out.png", error="")


def _cancel(queue: ImageQueue, job_id: str) -> None:
    """Cancel a job."""
    queue.cancel(job_id)


def test_running_before_older_queued() -> None:
    """A running job comes before an older queued one."""
    queue, clock = _make_queue(1_000_000.0)
    id_old = _enqueue(queue)
    clock[0] = 2_000_000.0
    id_new = _enqueue(queue)
    _start(queue, id_new)
    lib = queue.library()
    assert len(lib["queue"]) == 2
    assert lib["queue"][0]["id"] == id_new
    assert lib["queue"][1]["id"] == id_old


def test_queued_keep_order() -> None:
    """Queued ones keep their creation order."""
    queue, clock = _make_queue(1_000_000.0)
    id1 = _enqueue(queue)
    clock[0] = 2_000_000.0
    id2 = _enqueue(queue)
    clock[0] = 3_000_000.0
    id3 = _enqueue(queue)
    lib = queue.library()
    assert len(lib["queue"]) == 3
    assert lib["queue"][0]["id"] == id1
    assert lib["queue"][1]["id"] == id2
    assert lib["queue"][2]["id"] == id3


def test_cancelled_in_no_list() -> None:
    """A cancelled job is in no list."""
    queue, _clock = _make_queue(1_000_000.0)
    id_cancel = _enqueue(queue)
    _cancel(queue, id_cancel)
    lib = queue.library()
    for key in ("queue", "failed", "pictures", "deleted"):
        assert all(row["id"] != id_cancel for row in lib[key])


def test_row_has_exactly_listed_keys() -> None:
    """A row has exactly the listed keys, with the prompt and seed."""
    queue, _clock = _make_queue(1_000_000.0)
    _enqueue(queue)
    row_id = queue.conn.execute("SELECT id FROM image_jobs LIMIT 1").fetchone()["id"]
    _finish(queue, row_id)
    lib = queue.library()
    expected_keys = {
        "id",
        "status",
        "prompt",
        "width",
        "height",
        "seed",
        "requested_by",
        "created",
        "started",
        "finished",
        "deleted",
    }
    for key in ("queue", "failed", "pictures", "deleted"):
        for row in lib[key]:
            assert set(row.keys()) == expected_keys


def test_seed_none_when_none_given() -> None:
    """Seed is None when none was given."""
    queue, _clock = _make_queue(1_000_000.0)
    _enqueue(queue, seed=None)
    lib = queue.library()
    row = lib["queue"][0]
    assert row["seed"] is None


def test_delete_queued_returns_false() -> None:
    """Delete on queued gives False and changes nothing."""
    queue, _clock = _make_queue(1_000_000.0)
    id_q = _enqueue(queue)
    assert queue.delete(id_q) is False
    status = queue.conn.execute("SELECT deleted FROM image_jobs WHERE id = ?", (id_q,)).fetchone()[
        "deleted"
    ]
    assert status is None


def test_delete_running_returns_false() -> None:
    """Delete on running gives False and changes nothing."""
    queue, _clock = _make_queue(1_000_000.0)
    id_r = _enqueue(queue)
    _start(queue, id_r)
    assert queue.delete(id_r) is False


def test_delete_cancelled_returns_false() -> None:
    """Delete on cancelled gives False and changes nothing."""
    queue, _clock = _make_queue(1_000_000.0)
    id_c = _enqueue(queue)
    _cancel(queue, id_c)
    assert queue.delete(id_c) is False


def test_delete_unknown_returns_false() -> None:
    """Delete on unknown id gives False."""
    queue, _clock = _make_queue(1_000_000.0)
    assert queue.delete("img_0000000000000000") is False


def test_delete_already_deleted_returns_false() -> None:
    """Delete on already deleted gives False."""
    queue, _clock = _make_queue(1_000_000.0)
    id_d = _enqueue(queue)
    _finish(queue, id_d)
    queue.delete(id_d)
    assert queue.delete(id_d) is False


def test_delete_done_returns_true_moves_to_deleted() -> None:
    """Delete on done gives True and the row moves to deleted."""
    queue, _clock = _make_queue(1_000_000.0)
    id_d = _enqueue(queue)
    _finish(queue, id_d)
    assert queue.delete(id_d) is True
    lib = queue.library()
    assert len(lib["pictures"]) == 0
    assert len(lib["deleted"]) == 1
    assert lib["deleted"][0]["id"] == id_d


def test_delete_failed_returns_true_moves_to_deleted() -> None:
    """Delete on failed gives True and the row moves to deleted."""
    queue, _clock = _make_queue(1_000_000.0)
    id_f = _enqueue(queue)
    _start(queue, id_f)
    _finish(queue, id_f, status="failed")
    assert queue.delete(id_f) is True
    lib = queue.library()
    assert len(lib["failed"]) == 0
    assert len(lib["deleted"]) == 1


def test_restore_done_back_to_pictures() -> None:
    """Restore puts a done row back in pictures; a second restore gives False."""
    queue, _clock = _make_queue(1_000_000.0)
    id_r = _enqueue(queue)
    _finish(queue, id_r)
    queue.delete(id_r)
    assert queue.restore(id_r) is True
    lib = queue.library()
    assert len(lib["pictures"]) == 1
    assert lib["pictures"][0]["id"] == id_r
    assert queue.restore(id_r) is False


def test_failed_stays_failed_exactly_a_week() -> None:
    """A failed row is still in failed at exactly a week."""
    queue, clock = _make_queue(1_000_000.0)
    id_f = _enqueue(queue)
    _start(queue, id_f)
    _finish(queue, id_f, status="failed")
    # Exactly a week after finish
    clock[0] = 1_000_000.0 + WEEK_S
    lib = queue.library()
    assert len(lib["failed"]) == 1
    # One second after a week
    clock[0] = 1_000_000.0 + WEEK_S + 1
    lib = queue.library()
    assert len(lib["failed"]) == 0


def test_library_limit_one() -> None:
    """With three done rows, library(1) gives one picture and total 3."""
    queue, clock = _make_queue(1_000_000.0)
    ids = []
    for i in range(3):
        ids.append(_enqueue(queue))
        clock[0] = 1_000_000.0 + (i + 1) * 1000
        _finish(queue, ids[-1])
    lib = queue.library(limit=1)
    assert len(lib["pictures"]) == 1
    assert lib["total"] == 3


def test_library_limit_zero_clamps() -> None:
    """library(0) gives one picture (limit clamped to 1)."""
    queue, _clock = _make_queue(1_000_000.0)
    id1 = _enqueue(queue)
    _finish(queue, id1)
    lib = queue.library(limit=0)
    assert len(lib["pictures"]) == 1


def test_expired_empty_before_30_days() -> None:
    """Expired is empty one second before 30 days."""
    queue, clock = _make_queue(1_000_000.0)
    id_d = _enqueue(queue)
    _finish(queue, id_d)
    queue.delete(id_d)
    # One second before 30 days
    clock[0] = 1_000_000.0 + KEEP_DELETED_S - 1
    assert queue.expired() == []


def test_expired_names_row_at_exactly_30_days() -> None:
    """Expired names the row at exactly 30 days."""
    queue, clock = _make_queue(1_000_000.0)
    id_d = _enqueue(queue)
    _finish(queue, id_d)
    queue.delete(id_d)
    clock[0] = 1_000_000.0 + KEEP_DELETED_S
    assert queue.expired() == [id_d]


def test_forget_before_30_days_false() -> None:
    """Forget gives False before 30 days."""
    queue, clock = _make_queue(1_000_000.0)
    id_d = _enqueue(queue)
    _finish(queue, id_d)
    queue.delete(id_d)
    clock[0] = 1_000_000.0 + KEEP_DELETED_S - 1
    assert queue.forget(id_d) is False


def test_forget_not_deleted_false() -> None:
    """Forget gives False for a row that isn't deleted."""
    queue, clock = _make_queue(1_000_000.0)
    id_d = _enqueue(queue)
    _finish(queue, id_d)
    # Even if it's old enough, it isn't deleted
    clock[0] = 1_000_000.0 + KEEP_DELETED_S + 1000
    assert queue.forget(id_d) is False


def test_forget_after_30_days_true() -> None:
    """Forget gives True after 30 days for a deleted row."""
    queue, clock = _make_queue(1_000_000.0)
    id_d = _enqueue(queue)
    _finish(queue, id_d)
    queue.delete(id_d)
    clock[0] = 1_000_000.0 + KEEP_DELETED_S + 1
    assert queue.forget(id_d) is True
    rows = queue.conn.execute("SELECT COUNT(*) FROM image_jobs WHERE id = ?", (id_d,)).fetchone()[0]
    assert rows == 0


def test_no_prompt_key_in_jobs() -> None:
    """No row of jobs() has a prompt key."""
    queue, _clock = _make_queue(1_000_000.0)
    _enqueue(queue)
    items = queue.jobs()
    for item in items:
        assert "prompt" not in item


def test_library_keys() -> None:
    """Library returns exactly the right keys."""
    queue, _clock = _make_queue(1_000_000.0)
    lib = queue.library()
    assert set(lib.keys()) == {"queue", "failed", "pictures", "deleted", "total", "this_week"}


def test_this_week_count() -> None:
    """this_week counts done rows with finished >= now - WEEK_S."""
    queue, clock = _make_queue(1_000_000.0)
    id1 = _enqueue(queue)
    clock[0] = 1_000_000.0
    _finish(queue, id1, status="done")
    # Make finished recent
    clock[0] = 2_000_000.0
    id2 = _enqueue(queue)
    _finish(queue, id2, status="done")
    # Make this one old (finished before week ago)
    clock[0] = 1_000_000.0 + WEEK_S + 1000
    id3 = _enqueue(queue)
    _finish(queue, id3, status="done")
    # Now at a time where id1 and id2 are within the week
    clock[0] = 1_000_000.0 + WEEK_S + 2000
    lib = queue.library()
    assert lib["this_week"] == 2
    assert lib["total"] == 3
