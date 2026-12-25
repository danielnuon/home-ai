"""What ad4b left open: one card per answer for good, and the words of a stop."""

import sqlite3
from datetime import UTC, datetime, timedelta
from threading import RLock

import pytest

from aiplatform.pipeline_engine.build_orders import (
    MAX_TEXT,
    BuildOrder,
    BuildOrders,
    OrderError,
    digest_of,
    request_text,
)

START = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


class Desk:
    """A store on an empty database, with a clock the test moves."""

    def __init__(self) -> None:
        """Open the database."""
        self.now = START
        self.conn = sqlite3.connect(":memory:", isolation_level=None)
        self.store = BuildOrders(self.conn, RLock(), lambda: self.now)

    def propose(self, reply: str, kind: str = "new", item: str = "", **words: str) -> BuildOrder:
        """One order in the chat "t"."""
        title, text = words.get("title", "Plants"), words.get("text", "List them.")
        return self.store.propose(kind, title, text, item, "t", reply, outside=True)

    def rows(self) -> int:
        """How many orders are stored."""
        return int(self.conn.execute("SELECT COUNT(*) FROM build_orders").fetchone()[0])


@pytest.mark.parametrize("state", ["sent", "dismissed", "lapsed"])
def test_an_answered_card_never_comes_back_in_the_same_reply(state: str) -> None:
    """The refusal is the store's own, not an error from the database."""
    desk = Desk()
    order = desk.propose("r1")
    if state == "lapsed":
        desk.now += timedelta(days=8)
    else:
        desk.store.settle(order.id, state)
    with pytest.raises(OrderError, match=r"^One card per answer\.$"):
        desk.propose("r1")
    assert desk.rows() == 1
    assert desk.propose("r2").state == "open"


def test_a_new_order_is_stored_as_it_is_returned() -> None:
    """Every field, read back from the database."""
    desk = Desk()
    order = desk.propose("r1", title="  Plants ", text=" List them. ")
    assert order == BuildOrder(
        id=order.id,
        kind="new",
        title="Plants",
        text=request_text("Plants", "List them."),
        item=order.id,
        thread_id="t",
        reply_id="r1",
        outside=True,
        state="open",
        created=START.isoformat(),
        decided=None,
        digest=digest_of("new", order.id, "# Plants\n\nList them.\n"),
    )
    assert desk.store.in_thread("t") == [order]
    assert desk.store.check(order.id, order.digest) == order


def test_a_stop_keeps_only_the_reason_and_needs_no_title() -> None:
    """Its title is the work's own; whatever title came with it is ignored."""
    desk = Desk()
    work = desk.propose("r1")
    desk.store.settle(work.id, "sent")
    stop = desk.propose("r2", "stop", work.id, title="", text="  Changed my mind. ")
    assert (stop.title, stop.text, stop.item) == ("Plants", "Changed my mind.", work.id)
    assert stop.digest == digest_of("stop", work.id, "Changed my mind.")
    assert stop.id.startswith("stop-")
    assert desk.store.in_thread("t")[1] == stop


@pytest.mark.parametrize("text", ["", "  ", "x" * (MAX_TEXT + 1), "a\u202eb", "a\tb"])
def test_the_reason_of_a_stop_follows_the_same_rules(text: str) -> None:
    """Empty, too long or with hidden characters: refused, and nothing is stored."""
    desk = Desk()
    work = desk.propose("r1")
    desk.store.settle(work.id, "sent")
    with pytest.raises(OrderError):
        desk.propose("r2", "stop", work.id, text=text)
    assert desk.rows() == 1


def test_a_stop_can_be_proposed_again_after_not_now_but_never_for_a_stop() -> None:
    """Only an open stop blocks another one, and a stop is not work that can be stopped."""
    desk = Desk()
    work = desk.propose("r1")
    desk.store.settle(work.id, "sent")
    first = desk.propose("r2", "stop", work.id)
    desk.store.settle(first.id, "dismissed")
    second = desk.propose("r3", "stop", work.id)
    desk.store.settle(second.id, "sent")
    with pytest.raises(OrderError, match="Only work sent from this chat"):
        desk.propose("r4", "stop", second.id)


def test_every_refusal_leaves_no_row() -> None:
    """The full text of each, so the card can show it as it is."""
    desk = Desk()
    for reply in ("r1", "r2", "r3"):
        desk.propose(reply)
    with pytest.raises(OrderError, match=r"^Three cards already wait for the Owner\.$"):
        desk.propose("r4")
    with pytest.raises(OrderError, match=r"^Say new or stop\.$"):
        desk.propose("r4", "change")
    assert desk.rows() == 3
    desk.now += timedelta(days=8)
    with pytest.raises(OrderError) as caught:
        desk.propose("r4", "stop", "ob2-collect")
    assert str(caught.value) == (
        "Only work sent from this chat with Atlas can be stopped here. "
        "Claude and Codex decide about theirs."
    )
    assert desk.rows() == 3


def test_orders_of_one_second_keep_their_order_and_decided_is_the_time() -> None:
    """Three cards at the same moment come back as they were made."""
    desk = Desk()
    made = [desk.propose(reply).id for reply in ("r3", "r1", "r2")]
    assert [order.id for order in desk.store.in_thread("t")] == made
    desk.now += timedelta(hours=1)
    settled = desk.store.settle(made[0], "sent")
    assert settled.decided == desk.now.isoformat()
    assert [order.state for order in desk.store.in_thread("t")] == ["sent", "open", "open"]
