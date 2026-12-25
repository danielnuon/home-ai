"""Tests for BuildOrders.propose, in_thread, check and settle."""

import sqlite3
from datetime import UTC, datetime, timedelta
from threading import RLock

import pytest

from aiplatform.pipeline_engine.build_orders import (
    BuildOrders,
    OrderError,
    request_text,
)


def _make_conn():
    """Create an in-memory sqlite3 connection in autocommit mode."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _make_clock(base: datetime) -> tuple[datetime, callable]:
    """Return (clock, move) where clock returns the current time and move shifts it."""
    now = [base]

    def clock() -> datetime:
        return now[0]

    def move(delta: timedelta) -> None:
        now[0] = now[0] + delta

    return clock, move


def _make_store(conn, clock):
    """Create a BuildOrders store."""
    lock = RLock()
    return BuildOrders(conn, lock, clock)


def _new_order(store, clock, thread_id="t1", reply_id="r1", outside=False):
    """Create a new order and return its id."""
    order = store.propose(
        kind="new",
        title="Test",
        text="Do something",
        item="",
        thread_id=thread_id,
        reply_id=reply_id,
        outside=outside,
    )
    return order


class TestNewOrder:
    """Tests for creating a new order."""

    def test_new_order_is_open(self):
        """A new order is open."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        assert order.state == "open"

    def test_new_order_item_is_id(self):
        """Its item is its id."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        assert order.item == order.id

    def test_new_order_text_is_request_text(self):
        """Its text is request_text(title, text)."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        assert order.text == request_text("Test", "Do something")

    def test_in_thread_of_another_chat_is_empty(self):
        """in_thread of another chat is empty."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        _new_order(store, clock, thread_id="t1", reply_id="r1")
        orders = store.in_thread("t2")
        assert orders == []


class TestProposeRefusals:
    """Each refusal in the docstring of propose, with its exact words and no new row."""

    def _setup(self):
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        return _make_store(conn, clock)

    def test_bad_kind(self):
        """A bad kind raises with 'Say new or stop.'."""
        store = self._setup()
        with pytest.raises(OrderError, match=r"Say new or stop."):
            store.propose(
                kind="bad",
                title="T",
                text="X",
                item="",
                thread_id="t1",
                reply_id="r1",
                outside=False,
            )
        assert store.in_thread("t1") == []

    def test_second_order_for_one_reply(self):
        """A second order for one reply raises 'One card per answer.'."""
        store = self._setup()
        _new_order(store, store.clock, thread_id="t1", reply_id="r1")
        with pytest.raises(OrderError, match=r"One card per answer."):
            store.propose(
                kind="new",
                title="T",
                text="X",
                item="",
                thread_id="t1",
                reply_id="r1",
                outside=False,
            )

    def test_fourth_open_order(self):
        """A fourth open order raises 'Three cards already wait for the Owner.'."""
        store = self._setup()
        for i in range(3):
            _new_order(store, store.clock, thread_id=f"t{i}", reply_id=f"r{i}")
        with pytest.raises(OrderError, match=r"Three cards already wait for the Owner."):
            store.propose(
                kind="new",
                title="T",
                text="X",
                item="",
                thread_id="t3",
                reply_id="r3",
                outside=False,
            )

    def test_stop_unknown_id(self):
        """Stopping an unknown id raises."""
        store = self._setup()
        with pytest.raises(
            OrderError,
            match=r"Only work sent from this chat with Atlas can be stopped here",
        ):
            store.propose(
                kind="stop",
                title="T",
                text="X",
                item="atlas-00000000-000000-000000",
                thread_id="t1",
                reply_id="r1",
                outside=False,
            )

    def test_stop_ob2_collect(self):
        """Stopping 'ob2-collect' raises."""
        store = self._setup()
        with pytest.raises(
            OrderError,
            match=r"Only work sent from this chat with Atlas can be stopped here",
        ):
            store.propose(
                kind="stop",
                title="T",
                text="X",
                item="ob2-collect",
                thread_id="t1",
                reply_id="r1",
                outside=False,
            )

    def test_stop_open_order(self):
        """Stopping an open order raises."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock, thread_id="t1", reply_id="r1")
        # Order is still open, not sent
        with pytest.raises(
            OrderError,
            match=r"Only work sent from this chat with Atlas can be stopped here",
        ):
            store.propose(
                kind="stop",
                title="T",
                text="X",
                item=order.id,
                thread_id="t2",
                reply_id="r2",
                outside=False,
            )

    def test_stop_dismissed_order(self):
        """Stopping a dismissed order raises."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock, thread_id="t1", reply_id="r1")
        store.settle(order.id, "dismissed")
        with pytest.raises(
            OrderError,
            match=r"Only work sent from this chat with Atlas can be stopped here",
        ):
            store.propose(
                kind="stop",
                title="T",
                text="X",
                item=order.id,
                thread_id="t1",
                reply_id="r2",
                outside=False,
            )

    def test_second_open_stop_for_same_item(self):
        """A second open stop for the same item raises."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock, thread_id="t1", reply_id="r1")
        store.settle(order.id, "sent")
        # First stop
        stop1 = store.propose(
            kind="stop",
            title="Stop it",
            text="No more",
            item=order.id,
            thread_id="t2",
            reply_id="r2",
            outside=False,
        )
        assert stop1.state == "open"
        # Second stop for same item
        with pytest.raises(OrderError, match=r"A card to stop that is already waiting."):
            store.propose(
                kind="stop",
                title="Stop it again",
                text="Really no more",
                item=order.id,
                thread_id="t3",
                reply_id="r3",
                outside=False,
            )


class TestStopOfSentOrder:
    """A stop of a sent order carries that order's title and id."""

    def test_stop_carries_title_and_item(self):
        """A stop of a sent order carries that order's title and id."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock, thread_id="t1", reply_id="r1")
        store.settle(order.id, "sent")
        stop = store.propose(
            kind="stop",
            title="T",
            text="X",
            item=order.id,
            thread_id="t2",
            reply_id="r2",
            outside=False,
        )
        assert stop.title == order.title
        assert stop.item == order.id


class TestCheck:
    """Tests for check."""

    def test_check_returns_open_order(self):
        """Check returns an open order and changes nothing."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        result = store.check(order.id, order.digest)
        assert result.id == order.id
        assert result.state == "open"

    def test_check_refuses_another_digest(self):
        """Check refuses another digest."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        with pytest.raises(OrderError, match=r"The card changed. Read it again."):
            store.check(order.id, "wrongdigest")

    def test_check_refuses_unknown_id(self):
        """Check refuses an unknown id."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        with pytest.raises(OrderError, match=r"That card isn't there."):
            store.check("atlas-00000000-000000-000000", "digest")

    def test_check_refuses_sent_order(self):
        """Check refuses a sent order."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        store.settle(order.id, "sent")
        with pytest.raises(OrderError, match=r"That card was already answered."):
            store.check(order.id, order.digest)

    def test_check_refuses_dismissed_order(self):
        """Check refuses a dismissed order."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        store.settle(order.id, "dismissed")
        with pytest.raises(OrderError, match=r"That card was already answered."):
            store.check(order.id, order.digest)

    def test_check_refuses_lapsed_order(self):
        """Check refuses a lapsed order."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, move = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        # Move time past KEEP_DAYS
        move(timedelta(days=7, seconds=1))
        # Lapse happens on next method call
        with pytest.raises(OrderError, match=r"That card was already answered."):
            store.check(order.id, order.digest)


class TestSettle:
    """Tests for settle."""

    def test_settle_to_sent_sets_decided(self):
        """Settle to sent sets decided."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        result = store.settle(order.id, "sent")
        assert result.state == "sent"
        assert result.decided is not None

    def test_settle_to_dismissed_sets_decided(self):
        """Settle to dismissed sets decided."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        result = store.settle(order.id, "dismissed")
        assert result.state == "dismissed"
        assert result.decided is not None

    def test_second_settle_refused(self):
        """A second settle is refused."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        store.settle(order.id, "sent")
        with pytest.raises(OrderError, match=r"That card was already answered."):
            store.settle(order.id, "dismissed")

    def test_settle_state_open_refused(self):
        """The state 'open' is refused."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        order = _new_order(store, clock)
        with pytest.raises(OrderError, match=r"Say sent or dismissed."):
            store.settle(order.id, "open")


class TestLapse:
    """An order opened 7 days and 1 second ago is lapsed for every method."""

    def _setup_with_time(self, base):
        clock, move = _make_clock(base)
        conn = _make_conn()
        store = _make_store(conn, clock)
        return store, clock, move

    def test_lapse_for_every_method(self):
        """An order opened 7 days and 1 second ago is lapsed for every method."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        store, clock, move = self._setup_with_time(base)
        order = _new_order(store, clock)
        # Move past KEEP_DAYS
        move(timedelta(days=7, seconds=1))
        # in_thread should not show it as open
        orders = store.in_thread("t1")
        assert all(o.state != "open" for o in orders)
        # check should refuse it
        with pytest.raises(OrderError, match=r"That card was already answered."):
            store.check(order.id, order.digest)
        # settle should refuse it
        with pytest.raises(OrderError, match=r"That card was already answered."):
            store.settle(order.id, "sent")
        # propose should not count it as open
        # We need to create a new order to test this
        new_order = _new_order(store, clock, thread_id="t2", reply_id="r2")
        assert new_order.state == "open"

    def test_exactly_7_days_not_lapsed(self):
        """One of exactly 7 days is not lapsed."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        store, clock, move = self._setup_with_time(base)
        order = _new_order(store, clock)
        # Move exactly 7 days
        move(timedelta(days=7))
        # Should still be open
        result = store.check(order.id, order.digest)
        assert result.state == "open"


class TestSharedConnection:
    """A second BuildOrders on the same connection sees the same rows."""

    def test_second_store_sees_same_rows(self):
        """A second BuildOrders on the same connection sees the same rows."""
        base = datetime(2025, 1, 1, tzinfo=UTC)
        clock, _ = _make_clock(base)
        conn = _make_conn()
        store1 = _make_store(conn, clock)
        order = _new_order(store1, clock)
        store2 = _make_store(conn, clock)
        orders = store2.in_thread("t1")
        assert len(orders) == 1
        assert orders[0].id == order.id
