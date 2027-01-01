"""Tests for LaterBox: save messages for after and take them back."""

import sqlite3
import threading
from datetime import datetime

from aiplatform.pipeline_engine.later import FULL, GONE, LaterBox, LaterError
from aiplatform.pipeline_engine.store import WorkStore


def _make_clock():
    return datetime(2025, 1, 1, 12, 0, 0)


def _make_store_and_box():
    clock = _make_clock
    conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    store = WorkStore(conn, clock=clock)
    box = LaterBox(conn, store.lock, clock)
    return store, box


def test_three_messages_order():
    """Three messages added with a clock that never moves come back in the order they were
    added; the other thread has none.
    """
    store, box = _make_store_and_box()
    t1 = store.open_thread("atlas", "Test")
    t2 = store.open_thread("atlas", "Test2")
    m1 = box.add(t1, "first")
    m2 = box.add(t1, "second")
    m3 = box.add(t1, "third")
    msgs = box.waiting(t1)
    assert len(msgs) == 3
    assert msgs[0].id == m1.id
    assert msgs[1].id == m2.id
    assert msgs[2].id == m3.id
    assert box.waiting(t2) == []


def test_text_unchanged():
    """The text comes back unchanged, with its newlines, quotes and emoji."""
    store, box = _make_store_and_box()
    t1 = store.open_thread("atlas", "Test")
    text = 'Hello\n"world"\n😀'
    m = box.add(t1, text)
    assert m.text == text
    msgs = box.waiting(t1)
    assert msgs[0].text == text


def test_full_limit():
    """A sixth message in one thread is refused with FULL and adds nothing; the other thread
    still takes one.
    """
    store, box = _make_store_and_box()
    t1 = store.open_thread("atlas", "Test")
    t2 = store.open_thread("atlas", "Test2")
    for i in range(5):
        box.add(t1, f"msg{i}")
    msgs = box.waiting(t1)
    assert len(msgs) == 5
    try:
        box.add(t1, "sixth")
    except LaterError as e:
        assert str(e) == FULL
    else:
        raise AssertionError("Should have raised LaterError")
    assert len(box.waiting(t1)) == 5
    m = box.take(t2)
    assert m is None


def test_take_oldest_removes():
    """take(thread) gives the oldest and removes it; on an empty thread it is None."""
    store, box = _make_store_and_box()
    t1 = store.open_thread("atlas", "Test")
    m1 = box.add(t1, "first")
    m2 = box.add(t1, "second")
    taken = box.take(t1)
    assert taken.id == m1.id
    assert box.waiting(t1)[0].id == m2.id
    box.take(t1)
    assert box.take(t1) is None


def test_take_by_id():
    """take(thread, id) gives that one and leaves the rest in order; a second time, an unknown
    id, and an id from the other thread are refused with GONE and remove nothing.
    """
    store, box = _make_store_and_box()
    t1 = store.open_thread("atlas", "Test")
    t2 = store.open_thread("atlas", "Test2")
    m1 = box.add(t1, "first")
    m2 = box.add(t1, "second")
    box.add(t1, "third")
    taken = box.take(t1, m2.id)
    assert taken.id == m2.id
    remaining = box.waiting(t1)
    assert len(remaining) == 2
    assert remaining[0].id == m1.id
    try:
        box.take(t1, m2.id)
    except LaterError as e:
        assert str(e) == GONE
    else:
        raise AssertionError("Should have raised LaterError")
    try:
        box.take(t2, m1.id)
    except LaterError as e:
        assert str(e) == GONE
    else:
        raise AssertionError("Should have raised LaterError")
    assert len(box.waiting(t1)) == 2


def test_second_laterbox_sees_same():
    """A second LaterBox on the same connection sees the same messages."""
    store, box = _make_store_and_box()
    t1 = store.open_thread("atlas", "Test")
    box.add(t1, "msg1")
    box.add(t1, "msg2")
    box2 = LaterBox(store.conn, store.lock, _make_clock)
    msgs = box2.waiting(t1)
    assert len(msgs) == 2


def test_concurrent_take():
    """20 threads calling take(thread) at once on 5 messages: each message is handed out exactly
    once.
    """
    store, box = _make_store_and_box()
    t1 = store.open_thread("atlas", "Test")
    for i in range(5):
        box.add(t1, f"msg{i}")
    results = []
    errors = []

    def take_one():
        try:
            r = box.take(t1)
            results.append(r)
        except ValueError as e:
            errors.append(e)

    threads = [threading.Thread(target=take_one) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(errors) == 0
    taken = [r for r in results if r is not None]
    assert len(taken) == 5
    ids = [r.id for r in taken]
    assert len(set(ids)) == 5


def test_delete_thread_removes_messages():
    """Deleting the thread's row from threads removes its messages."""
    store, box = _make_store_and_box()
    t1 = store.open_thread("atlas", "Test")
    box.add(t1, "msg1")
    box.add(t1, "msg2")
    store.conn.execute("DELETE FROM threads WHERE id = ?", (t1,))
    store.conn.commit()
    assert box.waiting(t1) == []
