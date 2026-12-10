"""Work items in ``tasks.db``: stages, gates and the no-code rule (spec 17.3, 17.6, 17.10, 17.17).

Phase 11 slice 1, decision 234. ``WorkItems`` is the only writer of ``work_items``, ``stages``
and ``gates``; it enforces, in code rather than by an agent's cooperation:

- a stage with a gate is left only after that gate passed with a stored evidence path (17.6.7);
- gates are recorded only for the stage the item is in, so none can be passed ahead of time;
- implementation (any write outside ``docs/work/<WI>/``) only after G4, or G1 for R0 (17.17);
- risk classes never go down once the item has started, and raising R0 returns it to D1 (17.3);
- at most ``WIP_LIMIT`` items per product in D4-D7 (17.10);
- after ``MAX_REWORK`` failures at one gate the item is ``blocked`` for GOV-3 (17.10);
- returning to an earlier stage (a design or test change request) counts as a failure of that
  stage's gate and resets every later gate to ``pending``, so each must pass again (17.17);
- evidence paths stay inside ``docs/work/<WI>/``, and R2's G6 and G7 need an approval id.

Who may call which method (ENG-1 never records a gate) is the engine's check, made before it calls
in here; this module trusts its caller's identity and enforces only the work item's rules. It
also does not read the repository: the engine stores an evidence file before recording its gate.

Each change is one ``BEGIN IMMEDIATE`` transaction, so two engine threads cannot both pass the
WIP check or both advance the same item.
"""

import secrets
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from aiplatform.development import lifecycle
from aiplatform.task_store.store import migrate

ORIGINS: tuple[str, ...] = ("handoff", "direct", "maintenance", "incident")
"""``work_items.origin`` values (23.1)."""


OWNER_GATES_R2: frozenset[str] = frozenset({"G6", "G7"})
"""Gates an R2 item passes only with the Owner's approval (17.3)."""


def evidence_in_folder(work_item_id: str, evidence_path: str) -> bool:
    """Whether ``evidence_path`` is a file path inside ``docs/work/<work_item_id>/``."""
    prefix = f"docs/work/{work_item_id}/"
    parts = evidence_path.split("/")
    return (
        evidence_path.startswith(prefix)
        and len(evidence_path) > len(prefix)
        and ".." not in parts
        and "" not in parts[3:]
        and "." not in parts
        and "\\" not in evidence_path
    )


class GateError(RuntimeError):
    """A stage or gate change the pipeline's rules refuse."""


@dataclass(frozen=True)
class WorkItem:
    """One ``work_items`` row."""

    id: str
    product: str
    title: str
    origin: str
    risk_class: str
    state: str
    current_stage: str | None
    paused: bool
    budget_usd: float
    spent_usd: float
    created: str
    updated: str


def new_id() -> str:
    """A fresh work item id, ``WI-`` and six upper-case hex digits."""
    return f"WI-{secrets.token_hex(3).upper()}"


class WorkItems:
    """Pipeline B's view of ``tasks.db``."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        clock: Callable[[], datetime] | None = None,
        lock: "threading.RLock | None" = None,
    ):
        """Migrate ``conn`` (autocommit mode) and keep it; ``clock`` gives UTC now by default.

        Pass the lock of whatever else writes through ``conn`` (the engine's ``WorkStore.lock``)
        so the two never interleave transactions on one connection.
        """
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        migrate(conn)
        self.conn = conn
        self.clock = clock or (lambda: datetime.now(UTC))
        self.lock = lock or threading.RLock()

    def now(self) -> str:
        """The current time as stored."""
        return self.clock().isoformat()

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        """One immediate transaction: committed on success, rolled back on any error.

        Yields:
            sqlite3.Connection: The connection, inside the transaction.

        Raises:
            BaseException: Whatever the body raised, after the rollback.
        """
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            self.conn.execute("COMMIT")

    # Written by the local agent (wi1-wi3) --------------------------------------------------

    def create(
        self, product: str, title: str, origin: str, risk_class: str, *, budget_usd: float = 0.0
    ) -> str:
        """Insert a new work item before D0 and return its id.

        The row gets ``new_id()``, ``state = 'active'``, ``current_stage = NULL``, ``paused = 0``,
        ``spent_usd = 0`` and ``created == updated == self.now()``. Nothing is written to
        ``stages`` or ``gates``; ``advance`` starts D0.

        Args:
            product: The product (repository) the item belongs to; must not be empty.
            title: Short title for Work's boards; must not be empty after stripping.
            origin: One of ``ORIGINS``.
            risk_class: The proposed class; must be in ``lifecycle.ACCEPTED_CLASSES``.
            budget_usd: Cloud budget; must not be negative.

        Returns:
            The new id.

        Raises:
            ValueError: An empty product or title, an unknown origin or a negative budget.
            lifecycle.RiskClassError: The class is not accepted (R2 before Phase 13, R3, other).
        """  # noqa: DOC502 raised by the body queue task wi1 writes
        # Validate every argument BEFORE writing anything
        if not product:
            raise ValueError("product must not be empty")
        stripped_title = title.strip()
        if not stripped_title:
            raise ValueError("title must not be empty after stripping")
        if origin not in ORIGINS:
            raise ValueError(f"unknown origin: {origin!r}")
        if not budget_usd >= 0:  # also refuses NaN
            raise ValueError("budget_usd must not be negative")
        if risk_class not in lifecycle.ACCEPTED_CLASSES:
            raise lifecycle.RiskClassError(f"{risk_class!r} is not accepted")

        with self._write() as conn:
            work_item_id = new_id()
            conn.execute(
                "INSERT INTO work_items (id, product, title, origin, risk_class, "
                "state, current_stage, paused, spent_usd, budget_usd, created, updated) "
                "VALUES (?, ?, ?, ?, ?, 'active', NULL, 0, 0.0, ?, ?, ?)",
                (
                    work_item_id,
                    product,
                    stripped_title,
                    origin,
                    risk_class,
                    budget_usd,
                    self.now(),
                    self.now(),
                ),
            )
            return work_item_id

    def list_items(
        self, *, product: str | None = None, include_closed: bool = False
    ) -> list[WorkItem]:
        """Work items for Work's board, newest ``updated`` first, then ``id``.

        Args:
            product: Only this product's items when given.
            include_closed: Include ``done`` and ``cancelled`` items (left out by default).

        Returns:
            One ``WorkItem`` per row (``paused`` as a bool).
        """
        sql = "SELECT * FROM work_items WHERE 1 = 1"
        args: list[object] = []
        if product is not None:
            sql += " AND product = ?"
            args.append(product)
        if not include_closed:
            sql += " AND state NOT IN ('done', 'cancelled')"
        sql += " ORDER BY updated DESC, id ASC"
        return [_item(row) for row in self.conn.execute(sql, args)]

    def stage_history(self, work_item_id: str) -> list[dict[str, Any]]:
        """Every ``stages`` row of the item, oldest ``started`` first, then insertion order.

        Each dict has the keys ``stage``, ``role``, ``status``, ``started``, ``finished`` and
        ``evidence_path``. An unknown id gives an empty list.

        Args:
            work_item_id: The item.

        Returns:
            The rows as dicts.
        """
        rows = self.conn.execute(
            "SELECT stage, role, status, started, finished, evidence_path "
            "FROM stages WHERE work_item_id = ? "
            "ORDER BY started, rowid",
            (work_item_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    # Rules (Claude) ------------------------------------------------------------------------

    def get(self, work_item_id: str) -> WorkItem:
        """One work item.

        Args:
            work_item_id: The item.

        Returns:
            The item.

        Raises:
            KeyError: No such item.
        """
        row = self.conn.execute("SELECT * FROM work_items WHERE id = ?", (work_item_id,)).fetchone()
        if row is None:
            raise KeyError(work_item_id)
        return _item(row)

    def gate_status(self, work_item_id: str, gate: str) -> str | None:
        """The latest recorded status of ``gate`` for the item, or None if never recorded."""
        row = self.conn.execute(
            "SELECT status FROM gates WHERE work_item_id = ? AND gate = ? "
            "ORDER BY rowid DESC LIMIT 1",
            (work_item_id, gate),
        ).fetchone()
        return None if row is None else str(row["status"])

    def rework_count(self, work_item_id: str, gate: str) -> int:
        """How many times ``gate`` has failed for the item."""
        row = self.conn.execute(
            "SELECT count(*) FROM gates WHERE work_item_id = ? AND gate = ? AND status = 'failed'",
            (work_item_id, gate),
        ).fetchone()
        return int(row[0])

    def wip_count(self, product: str) -> int:
        """Active items of ``product`` whose current stage is in ``lifecycle.WIP_STAGES``."""
        marks = ",".join("?" * len(lifecycle.WIP_STAGES))
        row = self.conn.execute(
            f"SELECT count(*) FROM work_items WHERE product = ? AND state = 'active' "
            f"AND current_stage IN ({marks})",
            (product, *sorted(lifecycle.WIP_STAGES)),
        ).fetchone()
        return int(row[0])

    def implementation_allowed(self, work_item_id: str) -> bool:
        """Whether the item may have a branch, a worktree and writes outside its docs (17.17).

        True only while the item is active, not paused, at or past D4 on its path, and its
        ``lifecycle.implementation_gate`` has passed. Unknown ids are refused, not raised, so
        the tool server can call this on any request.

        Args:
            work_item_id: The item.

        Returns:
            Whether implementation writes are allowed now.
        """
        try:
            item = self.get(work_item_id)
            stages = lifecycle.path(item.risk_class)
        except (KeyError, lifecycle.RiskClassError):
            return False
        if item.state != "active" or item.paused or item.current_stage not in stages:
            return False
        if stages.index(item.current_stage) < stages.index("D4"):
            return False
        return self.gate_status(item.id, lifecycle.implementation_gate(item.risk_class)) == "passed"

    def record_gate(
        self,
        work_item_id: str,
        gate: str,
        status: str,
        *,
        evidence_path: str,
        approval_id: str | None = None,
    ) -> str:
        """Record a gate result for the item's current stage.

        A pass needs a non-empty ``evidence_path`` (17.6 rule 7). The ``MAX_REWORK``-th failure
        at one gate sets the item ``blocked`` for GOV-3 (17.10).

        Args:
            work_item_id: The item.
            gate: Must be the gate that closes the item's current stage.
            status: ``passed`` or ``failed``.
            evidence_path: Where the evidence is stored: ``docs/work/<WI>/...``, no ``..``.
            approval_id: The gate approval; required for R2's G6 and G7 (Owner, class P).

        Returns:
            The new ``gates`` row id.

        Raises:
            GateError: The item is not active, the gate is not its current stage's, a stage's
                gate already passed, the status is unknown, the evidence path is outside the
                work-item folder, or an R2 G6 or G7 pass has no approval.
        """
        if status not in {"passed", "failed"}:
            raise GateError(f"unknown gate status {status!r}")
        if not evidence_in_folder(work_item_id, evidence_path):
            raise GateError(f"{gate} evidence must be stored under docs/work/{work_item_id}/")
        with self._write() as conn:
            item = self.get(work_item_id)
            if item.state != "active":
                raise GateError(f"{item.id} is {item.state}")
            needs_owner = item.risk_class == "R2" and gate in OWNER_GATES_R2
            if status == "passed" and needs_owner and not approval_id:
                raise GateError(f"{gate} for an R2 item needs the Owner's approval")
            expected = lifecycle.GATE_AFTER.get(item.current_stage or "")
            if gate != expected:
                raise GateError(f"{gate} is not the gate of {item.id}'s stage {item.current_stage}")
            if self.gate_status(item.id, gate) == "passed":
                raise GateError(f"{gate} already passed for {item.id}")
            gate_id = self._insert_gate(item.id, gate, status, evidence_path, approval_id)
            state = item.state
            if status == "failed" and self.rework_count(item.id, gate) >= lifecycle.MAX_REWORK:
                state = "blocked"
            conn.execute(
                "UPDATE work_items SET state = ?, updated = ? WHERE id = ?",
                (state, self.now(), item.id),
            )
        return gate_id

    def advance(self, work_item_id: str) -> str | None:
        """Close the current stage and start the next one on the item's path.

        Before D0 this starts D0. After the last stage the item becomes ``done``.

        Args:
            work_item_id: The item.

        Returns:
            The stage now running, or None when the item is done.

        Raises:
            GateError: The item is paused or not active, its current stage's gate has not passed,
                or entering D4-D7 would exceed the product's WIP limit.
        """
        with self._write() as conn:
            item = self.get(work_item_id)
            if item.paused or item.state != "active":
                raise GateError(f"{item.id} is {'paused' if item.paused else item.state}")
            current = item.current_stage
            gate = lifecycle.GATE_AFTER.get(current or "")
            if gate is not None and self.gate_status(item.id, gate) != "passed":
                raise GateError(f"{item.id} cannot leave {current}: {gate} has not passed")
            following = lifecycle.next_stage(item.risk_class, current)
            entering_wip = following in lifecycle.WIP_STAGES and current not in lifecycle.WIP_STAGES
            if entering_wip and self.wip_count(item.product) >= lifecycle.WIP_LIMIT:
                raise GateError(f"{item.product} already has {lifecycle.WIP_LIMIT} items in D4-D7")
            now = self.now()
            conn.execute(
                "UPDATE stages SET status = 'done', finished = ? "
                "WHERE work_item_id = ? AND status = 'running'",
                (now, item.id),
            )
            if following is None:
                conn.execute(
                    "UPDATE work_items SET state = 'done', updated = ? WHERE id = ?", (now, item.id)
                )
                return None
            self._start_stage(item.id, following, now)
        return following

    def reclassify(self, work_item_id: str, risk_class: str) -> None:
        """Change the item's risk class; never downward once D0 has started (17.3).

        Raising an R0 item that is past D0 sends it back to D1 (one at D0 stays there), because R1
        and R2 need planning, design and tests before code (17.17). Any implementation permission
        it had ends with it.

        Args:
            work_item_id: The item.
            risk_class: The new class; must be in ``lifecycle.ACCEPTED_CLASSES``.

        Raises:
            lifecycle.RiskClassError: The class is not accepted, or would be lowered after start.
            GateError: The item is done or cancelled.
        """
        if risk_class not in lifecycle.ACCEPTED_CLASSES:
            raise lifecycle.RiskClassError(f"{risk_class!r} is not accepted yet")
        with self._write() as conn:
            item = self.get(work_item_id)
            if item.state in {"done", "cancelled"}:
                raise GateError(f"{item.id} is {item.state}")
            started = item.current_stage is not None
            if started and not lifecycle.may_raise(item.risk_class, risk_class):
                raise lifecycle.RiskClassError(f"{item.id} cannot go from {item.risk_class} down")
            now = self.now()
            conn.execute(
                "UPDATE work_items SET risk_class = ?, updated = ? WHERE id = ?",
                (risk_class, now, item.id),
            )
            new_path = lifecycle.path(risk_class)
            past_intake = started and item.current_stage != "D0"
            if past_intake and lifecycle.path(item.risk_class) != new_path:
                conn.execute(
                    "UPDATE stages SET status = 'returned', finished = ? "
                    "WHERE work_item_id = ? AND status = 'running'",
                    (now, item.id),
                )
                self._start_stage(item.id, "D1", now)

    def return_to(self, work_item_id: str, stage: str, *, evidence_path: str) -> None:
        """Send the item back to an earlier stage on its path (17.3, 17.17 change requests).

        Counts as one failure of ``stage``'s gate (a rework cycle, 17.10) and records every later
        gate the item had passed as ``pending``, so none of them carries over. The running stage
        becomes ``returned``. The ``MAX_REWORK``-th failure blocks the item, as in ``record_gate``.

        Args:
            work_item_id: The item.
            stage: An earlier stage on the item's path that has a gate.
            evidence_path: The change request, under ``docs/work/<WI>/``.

        Raises:
            GateError: The item is not active, the stage is not earlier on its path or has no
                gate, or the evidence path is outside the work-item folder.
        """
        if not evidence_in_folder(work_item_id, evidence_path):
            raise GateError(f"change requests must be stored under docs/work/{work_item_id}/")
        with self._write() as conn:
            item = self.get(work_item_id)
            if item.state != "active":
                raise GateError(f"{item.id} is {item.state}")
            stages = lifecycle.path(item.risk_class)
            current = item.current_stage
            gate = lifecycle.GATE_AFTER.get(stage)
            if gate is None or stage not in stages or current not in stages:
                raise GateError(f"{item.id} cannot return to {stage}")
            if stages.index(stage) >= stages.index(current):
                raise GateError(f"{stage} is not before {current}")
            now = self.now()
            later = [
                lifecycle.GATE_AFTER[s]
                for s in stages[stages.index(stage) + 1 :]
                if s in lifecycle.GATE_AFTER
            ]
            for later_gate in later:
                if self.gate_status(item.id, later_gate) == "passed":
                    self._insert_gate(item.id, later_gate, "pending", evidence_path)
            self._insert_gate(item.id, gate, "failed", evidence_path)
            conn.execute(
                "UPDATE stages SET status = 'returned', finished = ? "
                "WHERE work_item_id = ? AND status = 'running'",
                (now, item.id),
            )
            self._start_stage(item.id, stage, now)
            if self.rework_count(item.id, gate) >= lifecycle.MAX_REWORK:
                conn.execute("UPDATE work_items SET state = 'blocked' WHERE id = ?", (item.id,))

    def _insert_gate(
        self, work_item_id: str, gate: str, status: str, evidence: str, approval: str | None = None
    ) -> str:
        """Insert a ``gates`` row (inside a transaction) and return its id."""
        gate_id = f"GT-{secrets.token_hex(4).upper()}"
        self.conn.execute(
            "INSERT INTO gates (id, work_item_id, gate, status, approval_id, evidence_path) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (gate_id, work_item_id, gate, status, approval, evidence),
        )
        return gate_id

    def set_paused(self, work_item_id: str, paused: bool) -> None:
        """The Owner's pause (7.10): sessions hold at their next step, nothing advances.

        Args:
            work_item_id: The item.
            paused: True to pause, False to resume.

        Raises:
            GateError: The item is done or cancelled.
        """
        with self._write() as conn:
            item = self.get(work_item_id)
            if item.state in {"done", "cancelled"}:
                raise GateError(f"{item.id} is {item.state}")
            conn.execute(
                "UPDATE work_items SET paused = ?, updated = ? WHERE id = ?",
                (int(paused), self.now(), item.id),
            )

    def cancel(self, work_item_id: str) -> None:
        """Cancel the item: its running stage is ``returned`` and it never advances again.

        Args:
            work_item_id: The item.

        Raises:
            GateError: The item is already done or cancelled.
        """
        with self._write() as conn:
            item = self.get(work_item_id)
            if item.state in {"done", "cancelled"}:
                raise GateError(f"{item.id} is {item.state}")
            now = self.now()
            conn.execute(
                "UPDATE stages SET status = 'returned', finished = ? "
                "WHERE work_item_id = ? AND status = 'running'",
                (now, item.id),
            )
            conn.execute(
                "UPDATE work_items SET state = 'cancelled', updated = ? WHERE id = ?",
                (now, item.id),
            )

    def _start_stage(self, work_item_id: str, stage: str, now: str) -> None:
        """Insert a running ``stages`` row and point the item at it (inside a transaction)."""
        self.conn.execute(
            "INSERT INTO stages (id, work_item_id, stage, role, status, started) "
            "VALUES (?, ?, ?, ?, 'running', ?)",
            (
                f"ST-{secrets.token_hex(4).upper()}",
                work_item_id,
                stage,
                lifecycle.STAGE_LEAD[stage],
                now,
            ),
        )
        self.conn.execute(
            "UPDATE work_items SET current_stage = ?, updated = ? WHERE id = ?",
            (stage, now, work_item_id),
        )


def _item(row: sqlite3.Row) -> WorkItem:
    """A ``WorkItem`` from a ``work_items`` row."""
    return WorkItem(
        id=row["id"],
        product=row["product"],
        title=row["title"],
        origin=row["origin"],
        risk_class=row["risk_class"],
        state=row["state"],
        current_stage=row["current_stage"],
        paused=bool(row["paused"]),
        budget_usd=float(row["budget_usd"]),
        spent_usd=float(row["spent_usd"]),
        created=row["created"],
        updated=row["updated"],
    )
