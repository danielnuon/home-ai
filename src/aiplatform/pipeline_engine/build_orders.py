"""Work Atlas proposes for the build agents, until the Owner sends it (spec v2 section 19.3).

Security-critical. ``pipeline.start`` can only add a row here. Nothing in the engine can reach the
queue: Brain hands an order over after the Owner tapped Send on the exact text, and the queue
checks it again. So text Atlas read somewhere can at most put a card in front of the Owner.

- ``new``: a request for the factory. Its order id is also its work item id, so it starts with
  ``atlas-`` in the queue for good, and the queue refuses to merge it without a verdict from Claude
  or Codex (``scripts/local-coder/directed.py``).
- ``stop``: cancels a request that was sent from here. Work that Claude, Codex or the Owner's own
  idea chat started can't be named: they come first, and Atlas has no say over their work.

Queue tasks ad4a and ad4b write the bodies; the docstrings, signatures and constants are the
contract (pinned in ``test_pivot_contracts.py``).
"""

import hashlib
import secrets
import sqlite3
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import RLock
from typing import Any, cast

KINDS = ("new", "stop")
STATES = ("open", "sent", "dismissed", "lapsed")
MAX_TITLE = 80
MAX_TEXT = 4_000
"""Short enough to read whole on a phone; the card shows every character."""
MAX_OPEN = 3
"""Open cards at once, over all chats."""
KEEP_DAYS = 7
"""An open order older than this lapses."""
ORDER_ID = r"(atlas|stop)-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}"
"""Matched with ``re.fullmatch``. ``atlas-`` for ``new``, ``stop-`` for ``stop``."""
SCHEMA = """CREATE TABLE IF NOT EXISTS build_orders (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    item TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    reply_id TEXT NOT NULL UNIQUE,
    outside INTEGER NOT NULL,
    state TEXT NOT NULL,
    created TEXT NOT NULL,
    decided TEXT
)"""


class OrderError(ValueError):
    """An order that can't be made or decided; the message is safe to show."""


@dataclass(frozen=True)
class BuildOrder:
    """One proposal. ``outside`` is True when the chat had read web pages or mail before it.

    ``text`` is exactly what the queue gets for ``new``, and the reason for ``stop``. ``item`` is
    the work item: the order's own id for ``new``, the request to cancel for ``stop``. ``digest``
    is :func:`digest_of` of the row.
    """

    id: str
    kind: str
    title: str
    text: str
    item: str
    thread_id: str
    reply_id: str
    outside: bool
    state: str
    created: str
    decided: str | None
    digest: str


def new_id(kind: str, now: datetime) -> str:
    """A new order id: the prefix, ``now`` as ``%Y%m%d-%H%M%S`` and 6 random hex digits.

    Args:
        kind: One of :data:`KINDS`.
        now: The current time.

    Returns:
        The id, a full match of :data:`ORDER_ID`.
    """
    prefix = "atlas-" if kind == "new" else "stop-"
    timestamp = now.strftime("%Y%m%d-%H%M%S")
    random_hex = secrets.token_hex(3)
    return f"{prefix}{timestamp}-{random_hex}"


def digest_of(kind: str, item: str, text: str) -> str:
    r"""What a tap on Send is bound to.

    Args:
        kind: One of :data:`KINDS`.
        item: The work item.
        text: The order's text.

    Returns:
        The lowercase hex SHA-256 of ``f"{kind}\n{item}\n{text}"`` in UTF-8.
    """
    payload = f"{kind}\n{item}\n{text}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _has_invalid_chars(s: str, is_text: bool) -> bool:
    """Return True if s contains characters forbidden by the spec."""
    for ch in s:
        cat = unicodedata.category(ch)
        if cat.startswith("C") or cat.startswith("Zl") or cat.startswith("Zp"):
            if is_text and ch == "\n":
                continue
            return True
    return False


def request_text(title: str, text: str) -> str:
    r"""The request exactly as the Owner reads it and the queue gets it.

    ``f"# {title}\n\n{text}\n"`` with both parts stripped, once these hold:

    - the title has 1 to :data:`MAX_TITLE` characters on one line;
    - the text has 1 to :data:`MAX_TEXT` characters;
    - no character of either has a ``unicodedata.category`` that starts with ``C``, ``Zl`` or
      ``Zp``, except a newline in the text. So nothing on the card can be hidden or reordered.

    Args:
        title: The request in a few words.
        text: What to build and how the Owner will know it works.

    Returns:
        The request.

    Raises:
        OrderError: A rule is broken. The message says which, without quoting the words.
    """
    title = title.strip()
    text = text.strip()

    # Validate title: 1 to MAX_TITLE characters, one line
    if not title:
        raise OrderError("title must not be empty")
    if len(title) > MAX_TITLE:
        raise OrderError("title too long")
    if "\n" in title:
        raise OrderError("title must not contain line breaks")

    # Validate text: 1 to MAX_TEXT characters
    if not text:
        raise OrderError("text must not be empty")
    if len(text) > MAX_TEXT:
        raise OrderError("text too long")

    # Check forbidden characters
    for s, label in [(title, "title"), (text, "text")]:
        if _has_invalid_chars(s, label == "text"):
            raise OrderError(f"{label} contains invalid characters")

    return f"# {title}\n\n{text}\n"


class BuildOrders:
    """The orders in the engine's ``tasks.db``.

    Every method first lapses open orders older than :data:`KEEP_DAYS` (state ``lapsed``,
    ``decided`` the current time) and holds ``lock`` for its whole length.
    """

    def __init__(
        self, conn: sqlite3.Connection, lock: RLock, clock: Callable[[], datetime]
    ) -> None:
        """Create the table when it is missing.

        Args:
            conn: The engine's connection, in autocommit mode.
            lock: The store's lock.
            clock: The current time, timezone aware.
        """
        self.conn = conn
        self.lock = lock
        self.clock = clock
        with lock:
            conn.execute(SCHEMA)

    def _lapse_old(self) -> None:
        """Lapse open orders older than :data:`KEEP_DAYS`.

        Sets their state to ``lapsed`` and ``decided`` to the current time.
        """
        cutoff = (self.clock() - timedelta(days=KEEP_DAYS)).isoformat()
        self.conn.execute(
            "UPDATE build_orders SET state = 'lapsed', decided = ? "
            "WHERE state = 'open' AND created < ?",
            (self.clock().isoformat(), cutoff),
        )

    def _row_to_order(self, row: tuple[Any, ...]) -> BuildOrder:
        """Turn a database row into a :class:`BuildOrder`.

        Args:
            row: A row from the build_orders table.

        Returns:
            The :class:`BuildOrder` with a computed digest.
        """
        kind, item, text = row[1], row[4], row[3]
        return BuildOrder(
            id=row[0],
            kind=row[1],
            title=row[2],
            text=row[3],
            item=row[4],
            thread_id=row[5],
            reply_id=row[6],
            outside=bool(row[7]),
            state=row[8],
            created=row[9],
            decided=row[10],
            digest=digest_of(kind, item, text),
        )

    def _open_order(self, reply_id: str) -> tuple[Any, ...] | None:
        """Read an open order for a reply or return None.

        Args:
            reply_id: The reply to look up.

        Returns:
            The row or None if no open order exists.
        """
        result = self.conn.execute(
            "SELECT * FROM build_orders WHERE reply_id = ? AND state = 'open'",
            (reply_id,),
        ).fetchone()
        return cast(tuple[Any, ...] | None, result)

    def _count_open(self) -> int:
        """Count open orders.

        Returns:
            The count of open orders.
        """
        result = self.conn.execute(
            "SELECT COUNT(*) FROM build_orders WHERE state = 'open'",
        ).fetchone()[0]
        return cast(int, result)

    def propose(  # noqa: PLR0913,PLR0917 (one order has this many facts)
        self, kind: str, title: str, text: str, item: str, thread_id: str, reply_id: str,
        outside: bool,
    ) -> BuildOrder:  # fmt: skip
        """Store an order for the Owner to look at. It starts nothing.

        Checked in this order, each an ``OrderError`` with these words:

        1. ``kind`` is one of :data:`KINDS`: "Say new or stop."
        2. This reply has no order yet: "One card per answer."
        3. Fewer than :data:`MAX_OPEN` are open: "Three cards already wait for the Owner."
        4. For ``new``, ``item`` is ignored and :func:`request_text` must accept the words. The
           stored ``title`` is the stripped title and ``text`` its result.
        5. For ``stop``, ``item`` must be the id of a ``new`` order here in state ``sent``:
           "Only work sent from this chat with Atlas can be stopped here. Claude and Codex decide
           about theirs." Then no open ``stop`` may name it: "A card to stop that is already
           waiting." ``title`` becomes that order's title, and ``text`` goes through the rules of
           :func:`request_text` and is stored stripped, without the heading.

        Args:
            kind: One of :data:`KINDS`.
            title: The request in a few words; ignored for ``stop``.
            text: The request, or why to stop.
            item: The request to stop.
            thread_id: The chat.
            reply_id: The reply the card belongs to.
            outside: Whether this chat had read web pages or mail.

        Returns:
            The stored order, ``open``.

        Raises:
            OrderError: A check failed; nothing is stored.
        """
        with self.lock:
            self._lapse_old()
            if kind not in KINDS:
                raise OrderError("Say new or stop.")
            # Check no order already exists for this reply
            row = self._open_order(reply_id)
            if row is not None:
                raise OrderError("One card per answer.")
            # Check open count
            open_count = self._count_open()
            if open_count >= MAX_OPEN:
                raise OrderError("Three cards already wait for the Owner.")
            now = self.clock().isoformat()
            if kind == "new":
                processed_title = title.strip()
                processed_text = request_text(title, text)
                order_id = new_id(kind, self.clock())
                self.conn.execute(
                    "INSERT INTO build_orders "
                    "(id, kind, title, text, item, thread_id, "
                    "reply_id, outside, state, created, decided) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        order_id,
                        kind,
                        processed_title,
                        processed_text,
                        order_id,
                        thread_id,
                        reply_id,
                        int(outside),
                        "open",
                        now,
                        None,
                    ),
                )
                return self._row_to_order(
                    self.conn.execute(
                        "SELECT * FROM build_orders WHERE id = ?", (order_id,)
                    ).fetchone()
                )
            else:
                # stop kind
                # item must be the id of a new order in state sent
                sent_row = self.conn.execute(
                    "SELECT * FROM build_orders WHERE id = ? AND kind = 'new' AND state = 'sent'",
                    (item,),
                ).fetchone()
                if sent_row is None:
                    raise OrderError(
                        "Only work sent from this chat with Atlas can be stopped here. "
                        "Claude and Codex decide about theirs."
                    )
                # No open stop may name it
                existing_stop = self.conn.execute(
                    "SELECT * FROM build_orders "
                    "WHERE item = ? AND kind = 'stop' AND state = 'open'",
                    (item,),
                ).fetchone()
                if existing_stop is not None:
                    raise OrderError("A card to stop that is already waiting.")
                processed_title = sent_row[2]  # title of the sent order
                processed_text = request_text(title, text)
                order_id = new_id(kind, self.clock())
                self.conn.execute(
                    "INSERT INTO build_orders "
                    "(id, kind, title, text, item, thread_id, "
                    "reply_id, outside, state, created, decided) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        order_id,
                        kind,
                        processed_title,
                        processed_text,
                        item,
                        thread_id,
                        reply_id,
                        int(outside),
                        "open",
                        now,
                        None,
                    ),
                )
                return self._row_to_order(
                    self.conn.execute(
                        "SELECT * FROM build_orders WHERE id = ?", (order_id,)
                    ).fetchone()
                )

    def in_thread(self, thread_id: str) -> list[BuildOrder]:
        """The orders of one chat, oldest first.

        Args:
            thread_id: The chat.

        Returns:
            The orders in every state.
        """
        with self.lock:
            self._lapse_old()
            rows = self.conn.execute(
                "SELECT * FROM build_orders WHERE thread_id = ? ORDER BY created",
                (thread_id,),
            ).fetchall()
            return [self._row_to_order(r) for r in rows]

    def check(self, order_id: str, digest: str) -> BuildOrder:
        """The open order the Owner is looking at. Changes nothing.

        Args:
            order_id: The order.
            digest: What the Owner's card showed.

        Returns:
            The order.

        Raises:
            OrderError: No such order ("That card isn't there."); not open ("That card was already
                answered."); or another digest ("The card changed. Read it again.").
        """
        with self.lock:
            self._lapse_old()
            row = self.conn.execute(
                "SELECT * FROM build_orders WHERE id = ?",
                (order_id,),
            ).fetchone()
            if row is None:
                raise OrderError("That card isn't there.")
            if row[8] != "open":
                raise OrderError("That card was already answered.")
            order = self._row_to_order(row)
            if order.digest != digest:
                raise OrderError("The card changed. Read it again.")
            return order

    def settle(self, order_id: str, state: str) -> BuildOrder:
        """Close an open order after the Owner decided.

        Args:
            order_id: The order.
            state: ``sent`` or ``dismissed``.

        Returns:
            The order as stored now.

        Raises:
            OrderError: Another ``state`` ("Say sent or dismissed."), no such order, or it is not
                open, with the words of :meth:`check`.
        """
        with self.lock:
            self._lapse_old()
            if state not in ("sent", "dismissed"):
                raise OrderError("Say sent or dismissed.")
            row = self.conn.execute(
                "SELECT * FROM build_orders WHERE id = ?",
                (order_id,),
            ).fetchone()
            if row is None:
                raise OrderError("That card isn't there.")
            if row[8] != "open":
                raise OrderError("That card was already answered.")
            now = self.clock().isoformat()
            self.conn.execute(
                "UPDATE build_orders SET state = ?, decided = ? WHERE id = ?",
                (state, now, order_id),
            )
            return self._row_to_order(
                self.conn.execute("SELECT * FROM build_orders WHERE id = ?", (order_id,)).fetchone()
            )
