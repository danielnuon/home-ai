"""Memory items: the Owner's saved notes in ``personal.db`` (spec 15.9.2, 15.9.3, 15.9.7).

``MemoryStore`` is the only writer of ``memories`` and ``memory_events``. Every change adds one
``memory_events`` row with SHA-256 hashes of the item's text before and after, never the text,
so a forgotten item leaves only hashes behind (15.9.7). The store holds internal and public items
only: restricted items wait for Phase 10's ``personal-restricted.db`` (decision 113), so the
engine refuses to call ``save`` for one, and this store refuses a ``domain`` that is restricted.

What the store enforces itself, whatever the caller:

- text is stripped, not empty, and at most ``ITEM_MAX_CHARS`` characters;
- an item phrased as a standing order ("always approve ...") is refused (15.9.3: memory changes
  no permission);
- at most ``PINNED_MAX`` active items are pinned per scope (``scope`` and ``scope_id``);
- a forgotten item can be restored only within ``UNDO_MINUTES``.

The engine's source check on ``memory.save`` (the reference must be an Owner message in this
thread) is gate enforcement and stays in the engine (R3); this store trusts ``source``.
"""

import datetime as dt
import hashlib
import re
import secrets
import sqlite3
from collections.abc import Callable
from typing import Any

from aiplatform.personal import restricted
from aiplatform.personal.store import utc_now

ITEM_MAX_CHARS = 300
"""``chat_memory.item_max_chars`` [DEFAULT]; also a CHECK in the schema."""

PINNED_MAX = 10
"""``chat_memory.pinned_max`` [DEFAULT], per scope."""

UNDO_MINUTES = 10
"""How long Forget can be undone (15.9.7 [DEFAULT])."""

RESTRICTED_DOMAINS = restricted.RESTRICTED_DOMAINS | {"tax", "tenant", "family", "legal"}
"""Domains whose items belong in ``personal-restricted.db`` (15.9.2), refused until restricted
memory is built: every restricted store domain, plus the older names memory used for them
(decision 236). A superset, so a store domain can never slip into ``memory.db``."""

# The three patterns and the reasons below are the mock's (control_center/backends/mock/
# memory_rules.py), so the installed Brain and the preview refuse the same notes. Keep them equal.
STANDING_ORDER = re.compile(
    r"\b(?:always|automatically|auto)[\s-]*(?:approve|send|pay)\w*\b|\bauto-?send\w*\b", re.I
)
"""A note that would act as a permission. Memory changes no permission (15.9.3)."""

SECRET = re.compile(
    r"\b(?:password|passcode|pin|code|ssn|social security|account number)\b|\d{6,}", re.I
)
"""Codes, passwords and long numbers. Secrets are never kept (10.9)."""

RESTRICTED = re.compile(
    r"\b(?:health|doctor|pharmacy|insurance|medical|medicine|bank|tax|taxes|money|salary|"
    r"invest\w*|tenant|rent|rental|mom|dad|mother|father)\b",
    re.I,
)
"""Topics that make an item restricted; when in doubt it is restricted (15.9.2)."""

STANDING_ORDER_REASON = (
    "Not saved: a note can't approve, send or pay for anything. Set an approval rule in "
    "Settings instead."
)
SECRET_REASON = "Not saved: codes, passwords and account numbers are never kept in memory."
RESTRICTED_REASON = "Not saved: restricted notes arrive with the restricted domains."
TOO_LONG_REASON = f"Not saved: a note holds at most {ITEM_MAX_CHARS} characters."
EMPTY_REASON = "Write the note first."
GONE_REASON = "That note no longer exists."

SOURCE_EVENT = {
    "owner_said": "save",
    "owner_confirmed": "confirm",
    "learned": "learn",
    "imported": "import",
    "closing": "save",
}
"""The ``memory_events.action`` a save from each source records."""

PROPOSED_SOURCES = frozenset({"imported"})
"""Sources whose items are saved as ``proposed`` and wait for the Owner (15.9.3, 15.9.7)."""


class MemoryError(ValueError):
    """A change the store refuses; the message is safe to show the Owner."""


def text_hash(text: str | None) -> str | None:
    """Return the SHA-256 hex digest of ``text`` as UTF-8, or None for None."""
    return None if text is None else hashlib.sha256(text.encode()).hexdigest()


class MemoryStore:
    """The ``memories`` table and its event log."""

    def __init__(self, conn: sqlite3.Connection, *, clock: Callable[[], str] = utc_now) -> None:
        """Write through ``conn`` (autocommit, migrated); ``clock`` gives ISO UTC times."""
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self._clock = clock

    def _event(  # noqa: PLR0913, PLR0917 -- one event row's fields
        self,
        memory_id: str,
        action: str,
        before: str | None,
        after: str | None,
        actor: str,
        thread_id: str | None = None,
    ) -> None:
        """Add one ``memory_events`` row with the hashes of ``before`` and ``after``."""
        self.conn.execute(
            "INSERT INTO memory_events (memory_id, action, before_sha256, after_sha256, actor,"
            " thread_id, time) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                memory_id,
                action,
                text_hash(before),
                text_hash(after),
                actor,
                thread_id,
                self._clock(),
            ),
        )

    @staticmethod
    def new_id() -> str:
        """A new item id, ``mem_`` and 12 hex digits."""
        return "mem_" + secrets.token_hex(6)

    def get(self, item_id: str) -> dict[str, Any] | None:
        """Return the item's row as a dict, or None."""
        row = self.conn.execute("SELECT * FROM memories WHERE id = ?", (item_id,)).fetchone()
        return None if row is None else dict(row)

    def save(  # noqa: PLR0913 -- one item's fields
        self,
        text: str,
        *,
        scope: str,
        kind: str,
        source: str,
        principal: str,
        actor: str,
        scope_id: str | None = None,
        domain: str | None = None,
        thread_id: str | None = None,
        message_sha256: str | None = None,
    ) -> str:
        """Save a new item and return its id.

        Steps, in order:

        1. ``self.check_text(text)`` gives the text to store (or raises).
        2. Restricted (15.9.2, decision 113): raise ``MemoryError(RESTRICTED_REASON)`` when
           ``domain in RESTRICTED_DOMAINS``, when ``RESTRICTED.search(text)``, or when the
           ``principals`` row with id ``principal`` has a ``relationship`` other than ``"self"``
           (a missing principal counts as not ``"self"``).
        3. ``source not in SOURCE_EVENT``: raise ``MemoryError(f"unknown source: {source}")``.
        4. Insert the row with ``id = self.new_id()``, ``status`` ``"proposed"`` when ``source in
           PROPOSED_SOURCES`` else ``"active"``, ``source_thread_id = thread_id``,
           ``source_message_sha256 = message_sha256``, ``created`` and ``updated`` both
           ``self._clock()``, ``pinned`` 0, ``use_count`` 0. Scope and kind values outside the
           schema's lists fail in SQLite (``sqlite3.IntegrityError``); let that propagate.
        5. ``self._event(id, SOURCE_EVENT[source], None, text, actor, thread_id)``.

        Args:
            text: The note, in the Owner's words.
            scope: ``owner``, ``domain``, ``space``, ``product``, ``idea`` or ``lead``.
            kind: ``fact``, ``preference`` or ``avoid``.
            source: A key of ``SOURCE_EVENT``.
            principal: The principal it is about (a ``principals`` id).
            actor: Who saved it, for the event row.
            scope_id: The space, product, idea or lead id for those scopes.
            domain: The item's domain, if any.
            thread_id: The thread it was said in.
            message_sha256: The source message's hash (15.9.3).

        Returns:
            The new item's id.

        Raises:
            MemoryError: When the item is restricted or the source is unknown.
        """
        text = self.check_text(text)
        row = self.conn.execute(
            "SELECT relationship FROM principals WHERE id = ?", (principal,)
        ).fetchone()
        if (
            domain in RESTRICTED_DOMAINS
            or RESTRICTED.search(text)
            or row is None
            or row["relationship"] != "self"
        ):
            raise MemoryError(RESTRICTED_REASON)
        if source not in SOURCE_EVENT:
            raise MemoryError(f"unknown source: {source}")
        item_id = self.new_id()
        now = self._clock()
        status = "proposed" if source in PROPOSED_SOURCES else "active"
        self.conn.execute(
            "INSERT INTO memories (id, scope, scope_id, domain, principal, kind, text, source,"
            " source_thread_id, source_message_sha256, status, pinned, created, updated,"
            " use_count) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 0)",
            (
                item_id,
                scope,
                scope_id,
                domain,
                principal,
                kind,
                text,
                source,
                thread_id,
                message_sha256,
                status,
                now,
                now,
            ),
        )
        self._event(item_id, SOURCE_EVENT[source], None, text, actor, thread_id)
        return item_id

    @staticmethod
    def check_text(text: str) -> str:
        """Return ``text.strip()`` if a note may hold it, else raise ``MemoryError``.

        Checks in this order, each raising ``MemoryError`` with the named reason: empty after
        stripping (``EMPTY_REASON``); longer than ``ITEM_MAX_CHARS`` characters
        (``TOO_LONG_REASON``); ``STANDING_ORDER.search`` (``STANDING_ORDER_REASON``);
        ``SECRET.search`` (``SECRET_REASON``).

        Raises:
            MemoryError: When the text is empty after stripping, longer than
                ``ITEM_MAX_CHARS``, or matches the standing-order or secret pattern.

        Args:
            text: The note as given.

        Returns:
            The stripped text.
        """
        text = text.strip()
        if not text:
            raise MemoryError(EMPTY_REASON)
        if len(text) > ITEM_MAX_CHARS:
            raise MemoryError(TOO_LONG_REASON)
        if STANDING_ORDER.search(text):
            raise MemoryError(STANDING_ORDER_REASON)
        if SECRET.search(text):
            raise MemoryError(SECRET_REASON)
        return text

    def items(self, *, status: str | None = None, scope: str | None = None) -> list[dict[str, Any]]:
        """Return items as dicts, pinned first, then newest ``updated`` first, then by ``id``.

        Args:
            status: Only items with this status, when given.
            scope: Only items with this scope, when given.

        Returns:
            The rows.
        """
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if scope is not None:
            clauses.append("scope = ?")
            params.append(scope)
        where = ""
        if clauses:
            where = "WHERE " + " AND ".join(clauses)
        sql = f"SELECT * FROM memories {where} ORDER BY pinned DESC, updated DESC, id"
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def edit(self, item_id: str, text: str, *, actor: str) -> None:
        """Replace an item's text after ``check_text`` and the ``RESTRICTED`` text pattern.

        Sets ``updated`` to ``self._clock()`` and records ``_event(item_id, "edit", old, new,
        actor)``. Editing to the same text changes nothing and records nothing.

        Refusals, each a ``MemoryError``: no such item (``GONE_REASON``), or the new text fails
        the checks (``RESTRICTED.search`` gives ``RESTRICTED_REASON``).

        Raises:
            MemoryError: When the item does not exist, or the new text is empty, too long,
                a standing order, a secret, or matches the restricted pattern.

        Args:
            item_id: The item.
            text: Its new text.
            actor: Who changed it, for the event row.
        """
        row = self.get(item_id)
        if row is None:
            raise MemoryError(GONE_REASON)
        new_text = self.check_text(text)
        if RESTRICTED.search(new_text):
            raise MemoryError(RESTRICTED_REASON)
        old_text = row["text"]
        if new_text == old_text:
            return
        now = self._clock()
        self.conn.execute(
            "UPDATE memories SET text = ?, updated = ? WHERE id = ?",
            (new_text, now, item_id),
        )
        self._event(item_id, "edit", old_text, new_text, actor)

    def set_pinned(self, item_id: str, pinned: bool, *, actor: str) -> None:
        """Pin or unpin an item, recording ``_event(item_id, "pin", None, None, actor)``.

        Pinning a non-active item raises ``MemoryError("Only active notes can be pinned.")``.
        Pinning when ``PINNED_MAX`` active items with the same ``scope`` and ``scope_id`` (NULL
        matches NULL) are already pinned raises ``MemoryError(f"At most {PINNED_MAX} notes can be
        pinned here.")``. Setting the value it already has changes nothing and records nothing.

        Refusals, each a ``MemoryError``: No such item (``GONE_REASON``), or as above.

        Raises:
            MemoryError: When the item does not exist, is not active (pinning), or the
                pin limit is reached.

        Args:
            item_id: The item.
            pinned: Pin (True) or unpin (False).
            actor: Who changed it, for the event row.
        """
        row = self.get(item_id)
        if row is None:
            raise MemoryError(GONE_REASON)
        if pinned and row["status"] != "active":
            raise MemoryError("Only active notes can be pinned.")
        if bool(row["pinned"]) == pinned:
            return
        if pinned:
            # Count currently pinned active items with same scope and scope_id
            # NULL matches NULL
            rows = self.conn.execute(
                "SELECT COUNT(*) AS cnt FROM memories WHERE status = 'active' AND pinned = 1"
                " AND scope = ? AND ((scope_id = ?) OR (scope_id IS NULL AND ? IS NULL))",
                (row["scope"], row["scope_id"], row["scope_id"]),
            ).fetchone()
            if rows["cnt"] >= PINNED_MAX:
                raise MemoryError(f"At most {PINNED_MAX} notes can be pinned here.")
        self.conn.execute(
            "UPDATE memories SET pinned = ? WHERE id = ?",
            (1 if pinned else 0, item_id),
        )
        self._event(item_id, "pin", None, None, actor)

    def confirm(self, item_id: str, *, actor: str) -> None:
        """Make a ``proposed`` item ``active`` (``_event(item_id, "confirm", None, None, actor)``).

        Refusals, each a ``MemoryError``: No such item (``GONE_REASON``), or it is not
                proposed (``"That note is not waiting for you."``).

        Raises:
            MemoryError: When the item does not exist or is not proposed.

        Args:
            item_id: The item.
            actor: Who confirmed it, for the event row.
        """
        row = self.get(item_id)
        if row is None:
            raise MemoryError(GONE_REASON)
        if row["status"] != "proposed":
            raise MemoryError("That note is not waiting for you.")
        self.conn.execute(
            "UPDATE memories SET status = 'active' WHERE id = ?",
            (item_id,),
        )
        self._event(item_id, "confirm", None, None, actor)

    def forget(self, item_id: str, *, actor: str) -> dict[str, Any]:
        """Delete an item and return its row, so Brain can offer Undo for ``UNDO_MINUTES``.

        Records ``_event(item_id, "forget", text, None, actor)``: the event keeps only the hash.
        Items that this one superseded keep their row; their ``supersedes_id`` pointer is the
        one on the new item, so nothing else changes. If another item's ``supersedes_id`` points
        at this one, set it to NULL first (the foreign key would refuse the delete).

        Returns:
            The deleted row with an extra key ``"forgotten_at"`` set to ``self._clock()``.

        Raises:
            MemoryError: No such item (``GONE_REASON``).

        Args:
            item_id: The item.
            actor: Who forgot it, for the event row.
        """
        row = self.get(item_id)
        if row is None:
            raise MemoryError(GONE_REASON)
        text = row["text"]
        # Clear supersedes_id on any item pointing at this one
        self.conn.execute(
            "UPDATE memories SET supersedes_id = NULL WHERE supersedes_id = ?",
            (item_id,),
        )
        self._event(item_id, "forget", text, None, actor)
        self.conn.execute("DELETE FROM memories WHERE id = ?", (item_id,))
        out = dict(row)
        out["forgotten_at"] = self._clock()
        return out

    def restore(self, forgotten: dict[str, Any], *, actor: str) -> None:
        """Put back a row ``forget`` returned, if ``UNDO_MINUTES`` have not passed.

        Compares ``self._clock()`` with ``forgotten["forgotten_at"]`` as datetimes; at exactly
        ``UNDO_MINUTES`` or later raise ``MemoryError("Too late to undo: that note is gone.")``.
        An item with that id already present raises ``MemoryError("That note is already
        back.")``. Otherwise insert every column of the row except ``forgotten_at``, and record
        ``_event(id, "save", None, text, actor)``.

        Raises:
            MemoryError: As above.

        Args:
            forgotten: The row ``forget`` returned.
            actor: Who restored it, for the event row.
        """
        forgotten_at = dt.datetime.fromisoformat(forgotten["forgotten_at"])
        now = dt.datetime.fromisoformat(self._clock())
        if (now - forgotten_at).total_seconds() >= UNDO_MINUTES * 60:
            raise MemoryError("Too late to undo: that note is gone.")
        item_id = forgotten["id"]
        if self.get(item_id) is not None:
            raise MemoryError("That note is already back.")
        cols = [
            "id",
            "scope",
            "scope_id",
            "domain",
            "principal",
            "kind",
            "text",
            "source",
            "source_thread_id",
            "source_message_sha256",
            "status",
            "supersedes_id",
            "pinned",
            "created",
            "updated",
            "last_used",
            "use_count",
        ]
        values = [forgotten[c] for c in cols]
        placeholders = ", ".join("?" for _ in cols)
        self.conn.execute(
            f"INSERT INTO memories ({', '.join(cols)}) VALUES ({placeholders})",
            values,
        )
        self._event(item_id, "save", None, forgotten["text"], actor)
