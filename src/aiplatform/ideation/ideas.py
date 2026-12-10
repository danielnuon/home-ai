"""Ideas in ``tasks.db``: states, the Owner's checkpoints, IG1 and G1 (spec 16.2-16.9).

Phase 12 slice 1, decision 237. ``Ideas`` is the only writer of ``ideas``, ``assumptions``,
``idea_events`` and idea rows in ``gates``; it enforces, in code rather than by an agent's
cooperation:

- an idea leaves CAPTURED, FRAMED and EXPLORED only after the Owner confirmed it there (16.3);
- every step forward names its stored output inside ``docs/product/ideas/<slug>/`` (16.8);
- only the Owner's IG1 decision moves an idea off SYNTHESIZED; ``go`` needs readiness scores
  before the package goes to review; experiments stop after ``MAX_EXPERIMENT_LOOPS`` (16.3 I6);
- G1 approves only an idea whose rubric passes on the stored assumptions (16.6);
- a restricted idea never has cloud on, checked here and by a ``tasks.db`` trigger (16.9), and
  once the Owner confirms the data class it can only be raised;
- every decision, with its reason and the Owner's reference, goes in ``idea_events``, the
  idea's decision log (16.7 rule 5). Nothing here deletes an event.

Who may call which method is the engine's check: an ``owner_ref`` or ``approval_id`` is the id
of the Owner's message or class P approval, which the engine verified before calling. This
module only refuses a missing one. It does not read the idea workspace either: the engine stores
a file before naming it as evidence. Each change is one ``BEGIN IMMEDIATE`` transaction.
"""

import json
import re
import secrets
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from aiplatform.ideation import lifecycle, rubric
from aiplatform.task_store.store import migrate


class IdeaError(RuntimeError):
    """A change the ideation pipeline's rules refuse."""


@dataclass(frozen=True)
class Idea:
    """One ``ideas`` row; ``readiness`` is the stored rubric scores, or None before scoring."""

    id: str
    slug: str
    title: str
    summary: str
    state: str
    data_class: str
    cloud: bool
    paused: bool
    withdrawn: bool
    thread_id: str | None
    parked_from: str | None
    experiment_loops: int
    pivots: int
    readiness: dict[str, int] | None
    created: str
    updated: str


def new_id() -> str:
    """A fresh idea id, ``IDEA-`` and six upper-case hex digits."""
    return f"IDEA-{secrets.token_hex(3).upper()}"


def valid_slug(slug: str) -> bool:
    """Whether ``slug`` fits ``lifecycle.SLUG_PATTERN`` exactly."""
    return re.fullmatch(lifecycle.SLUG_PATTERN, slug) is not None


class Ideas:
    """Pipeline A's view of ``tasks.db``."""

    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], datetime] | None = None):
        """Migrate ``conn`` (autocommit mode) and keep it; ``clock`` gives UTC now by default."""
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        migrate(conn)
        self.conn = conn
        self.clock = clock or (lambda: datetime.now(UTC))
        self.lock = threading.RLock()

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

    # Written by the local agent (i1-i5) ------------------------------------------------

    def create(
        self, slug: str, title: str, summary: str = "", *, thread_id: str | None = None
    ) -> str:
        """Capture a new idea and return its id (16.3 I0).

        The row gets ``new_id()``, ``state = 'CAPTURED'``, ``data_class =
        lifecycle.DEFAULT_DATA_CLASS``, ``cloud = 0``, ``title.strip()``, ``summary.strip()``
        and ``created == updated == self.now()``. One ``idea_events`` row is written in the same
        transaction: ``action = 'capture'``, ``from_state`` NULL, ``to_state = 'CAPTURED'``.

        Args:
            slug: The idea's folder name; must pass ``valid_slug``.
            title: Shown on the ideas board; not blank.
            summary: The Owner's own words.
            thread_id: The idea's thread with the Ideation Lead, if one exists.

        Returns:
            The new id.

        Raises:
            IdeaError: The slug is invalid or already used, or the title is blank.
        """
        if not valid_slug(slug):
            raise IdeaError(f"invalid slug: {slug!r}")
        stripped_title = title.strip()
        if not stripped_title:
            raise IdeaError("title must not be blank")
        stripped_summary = summary.strip()
        with self._write():
            if self.conn.execute("SELECT 1 FROM ideas WHERE slug = ?", (slug,)).fetchone():
                raise IdeaError(f"slug already used: {slug!r}")
            idea_id = new_id()
            now = self.now()
            self.conn.execute(
                "INSERT INTO ideas (id, slug, title, summary, state, data_class, cloud, "
                "thread_id, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    idea_id,
                    slug,
                    stripped_title,
                    stripped_summary,
                    "CAPTURED",
                    lifecycle.DEFAULT_DATA_CLASS,
                    0,
                    thread_id,
                    now,
                    now,
                ),
            )
            self.conn.execute(
                "INSERT INTO idea_events (id, idea_id, action, from_state, to_state, "
                "owner_ref, evidence_path, reason, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    f"IE-{secrets.token_hex(4).upper()}",
                    idea_id,
                    "capture",
                    None,
                    "CAPTURED",
                    None,
                    None,
                    "",
                    now,
                ),
            )
        return idea_id

    def list_ideas(self, *, include_closed: bool = False) -> list[Idea]:
        """Every idea for the ideas board, newest ``updated`` first, then by id.

        Args:
            include_closed: Also return ideas in ``lifecycle.CLOSED`` states and withdrawn ones.

        Returns:
            The ideas.
        """
        if include_closed:
            sql = "SELECT * FROM ideas ORDER BY updated DESC, id"
            params: tuple[str, ...] = ()
        else:
            closed = sorted(lifecycle.CLOSED)
            sql = (
                "SELECT * FROM ideas WHERE withdrawn = 0 "
                "AND state NOT IN (?, ?) ORDER BY updated DESC, id"
            )
            params = tuple(closed)
        rows = self.conn.execute(sql, params).fetchall()
        return [_idea(row) for row in rows]

    def history(self, idea_id: str) -> list[dict[str, Any]]:
        """The idea's decision log, oldest first (``rowid`` order).

        Args:
            idea_id: The idea.

        Returns:
            One dict per ``idea_events`` row with keys ``action``, ``from_state``, ``to_state``,
            ``owner_ref``, ``evidence_path``, ``reason`` and ``at``.

        Raises:
            KeyError: No such idea.
        """  # noqa: DOC502 KeyError from get
        self.get(idea_id)
        rows = self.conn.execute(
            "SELECT action, from_state, to_state, owner_ref, evidence_path, reason, at "
            "FROM idea_events WHERE idea_id = ? ORDER BY rowid",
            (idea_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def add_assumption(self, idea_id: str, text: str, impact: str, grade: str = "E0") -> str:
        """Add an assumption to the idea's ledger and return its id, ``A-`` and six hex digits.

        Stored with ``status = 'open'`` and ``accepted_by_owner = 0``.

        Args:
            idea_id: The idea; must exist and not be closed.
            text: Not blank; stored stripped.
            impact: One of ``rubric.IMPACTS``.
            grade: One of ``rubric.GRADES``.

        Returns:
            The new assumption id.

        Raises:
            IdeaError: The idea is closed, the text is blank, or impact or grade is unknown.
            KeyError: No such idea.
        """  # noqa: DOC503 KeyError from _open
        text = text.strip()
        if not text:
            raise IdeaError("text must not be blank")
        if impact not in rubric.IMPACTS:
            raise IdeaError(f"impact {impact!r} not in {rubric.IMPACTS}")
        if grade not in rubric.GRADES:
            raise IdeaError(f"grade {grade!r} not in {rubric.GRADES}")
        with self._write():
            self._open(idea_id)
            aid = f"A-{secrets.token_hex(3).upper()}"
            self.conn.execute(
                "INSERT INTO assumptions "
                "(id, idea_id, text, impact, evidence_grade, status, accepted_by_owner) "
                "VALUES (?, ?, ?, ?, ?, 'open', 0)",
                (aid, idea_id, text, impact, grade),
            )
            return aid

    def set_flag(self, idea_id: str, flag: str, value: bool, *, owner_ref: str) -> None:
        """Pause or resume work on an idea, or withdraw or reopen it, from the ideas board.

        ``flag`` maps to its column through a fixed dict, never by formatting it into SQL:
        ``{"paused": "paused", "withdrawn": "withdrawn"}``. The idea must not be closed. A
        withdrawn idea can only be reopened (``withdrawn`` set False): setting ``paused`` on it
        is refused. Setting a flag to the value it already has is refused. The change and one
        ``idea_events`` row (``action`` = ``pause``, ``unpause``, ``withdraw`` or ``reopen``,
        ``from_state == to_state`` = the idea's state, ``owner_ref``) are written in one
        transaction, and ``updated`` becomes ``self.now()``.

        Args:
            idea_id: The idea.
            flag: ``paused`` or ``withdrawn``.
            value: The new value.
            owner_ref: The Owner's message; not blank.

        Raises:
            IdeaError: Unknown flag, blank ``owner_ref``, a closed idea, pausing a withdrawn
                idea, or no change.
            KeyError: No such idea.
        """  # noqa: DOC503 KeyError from get
        _need(owner_ref, "owner_ref")
        flag_map = {"paused": "paused", "withdrawn": "withdrawn"}
        if flag not in flag_map:
            raise IdeaError(f"unknown flag: {flag}")
        column = flag_map[flag]
        action_map = {"paused": ("pause", "unpause"), "withdrawn": ("withdraw", "reopen")}
        action_true, action_false = action_map[flag]
        action = action_true if value else action_false
        with self._write():
            idea = self.get(idea_id)
            if idea.state in lifecycle.CLOSED:
                raise IdeaError(f"idea is closed: {idea.state}")
            if flag == "paused" and idea.withdrawn:
                raise IdeaError("cannot pause a withdrawn idea")
            if getattr(idea, flag) == value:
                raise IdeaError(f"no change: {flag} is already {value}")
            self.conn.execute(
                f"UPDATE ideas SET {column} = ?, updated = ? WHERE id = ?",
                (int(value), self.now(), idea_id),
            )
            self._event(idea, action, idea.state, owner_ref=owner_ref)

    # Written by Claude ---------------------------------------------------------------------

    def get(self, idea_id: str) -> Idea:
        """One idea.

        Args:
            idea_id: The idea.

        Returns:
            The idea.

        Raises:
            KeyError: No such idea.
        """
        row = self.conn.execute("SELECT * FROM ideas WHERE id = ?", (idea_id,)).fetchone()
        if row is None:
            raise KeyError(idea_id)
        return _idea(row)

    def gate_status(self, idea_id: str, gate: str) -> str | None:
        """The latest recorded status of ``gate`` for the idea, or None if never recorded."""
        row = self.conn.execute(
            "SELECT status FROM gates WHERE idea_id = ? AND gate = ? ORDER BY rowid DESC LIMIT 1",
            (idea_id, gate),
        ).fetchone()
        return None if row is None else str(row["status"])

    def assumptions(self, idea_id: str) -> list[rubric.Assumption]:
        """The idea's assumptions as the rubric sees them, in ``rowid`` order."""
        rows = self.conn.execute(
            "SELECT id, impact, evidence_grade, accepted_by_owner FROM assumptions "
            "WHERE idea_id = ? ORDER BY rowid",
            (idea_id,),
        ).fetchall()
        return [
            rubric.Assumption(
                id=row["id"],
                impact=row["impact"] or "",
                grade=row["evidence_grade"] or "",
                accepted_by_owner=bool(row["accepted_by_owner"]),
            )
            for row in rows
        ]

    def confirmed(self, idea_id: str) -> bool:
        """Whether the Owner confirmed the idea in its current state since it last entered it.

        Entering is a logged move into the state from another (or the capture); events that
        leave the state unchanged, like a data class change or an accepted risk, do not reset it.
        """
        row = self.conn.execute("SELECT state FROM ideas WHERE id = ?", (idea_id,)).fetchone()
        if row is None:
            return False
        entered = self.conn.execute(
            "SELECT max(rowid) FROM idea_events WHERE idea_id = ? AND to_state = ? "
            "AND (from_state IS NULL OR from_state <> to_state)",
            (idea_id, row["state"]),
        ).fetchone()[0]
        found = self.conn.execute(
            "SELECT 1 FROM idea_events WHERE idea_id = ? AND action = 'confirm' "
            "AND to_state = ? AND rowid > ?",
            (idea_id, row["state"], entered or 0),
        ).fetchone()
        return found is not None

    def confirm(self, idea_id: str, owner_ref: str) -> None:
        """Record the Owner's confirmation at a checkpoint state (16.3 I0-I2).

        Args:
            idea_id: The idea.
            owner_ref: The Owner's confirming message or approval.

        Raises:
            IdeaError: No ``owner_ref``, or the idea is not open or not at a checkpoint.
        """
        _need(owner_ref, "the Owner's confirmation")
        with self._write():
            idea = self._progressing(idea_id)
            if idea.state not in lifecycle.CHECKPOINTS:
                raise IdeaError(f"{idea.id} at {idea.state} has no Owner checkpoint")
            self._event(idea, "confirm", idea.state, owner_ref=owner_ref)

    def advance(self, idea_id: str, *, evidence_path: str) -> str:
        """Take the ordinary step forward from the idea's state, once its output is stored.

        Args:
            idea_id: The idea.
            evidence_path: The stored output of the step, inside the idea's folder.

        Returns:
            The new state.

        Raises:
            IdeaError: The idea is not open, paused, or withdrawn; the evidence is outside its
                folder; a checkpoint is unconfirmed; or, from SYNTHESIZED, IG1 has not passed
                or the readiness scores are missing.
        """
        with self._write():
            idea = self._progressing(idea_id)
            _need_evidence(idea, evidence_path)
            try:
                target = lifecycle.next_state(idea.state)
            except lifecycle.IdeaStateError as exc:
                raise IdeaError(str(exc)) from exc
            if idea.state in lifecycle.CHECKPOINTS and not self.confirmed(idea.id):
                raise IdeaError(f"the Owner has not confirmed {idea.id} at {idea.state}")
            if idea.state == "SYNTHESIZED":
                if self.gate_status(idea.id, lifecycle.DIRECTION_GATE) != "passed":
                    raise IdeaError(f"{idea.id} needs the Owner's IG1 decision")
                if idea.readiness is None:
                    raise IdeaError(f"{idea.id} has no readiness scores")
            self._move(idea, "advance", target, evidence_path=evidence_path)
            return target

    def decide(self, idea_id: str, outcome: str, *, approval_id: str, reason: str) -> str:
        """Record the Owner's IG1 direction decision at SYNTHESIZED (16.3 I5, I6).

        ``go`` passes IG1 and leaves the idea at SYNTHESIZED until the package is stored.
        ``experiment`` and ``pivot`` reset IG1 to ``pending`` so the next synthesis needs a new
        decision; ``park`` and ``kill`` close or shelve the idea.

        Args:
            idea_id: The idea.
            outcome: One of ``lifecycle.DECISIONS``.
            approval_id: The Owner's class P approval.
            reason: Why, for the decision log; not blank.

        Returns:
            The idea's state afterwards.

        Raises:
            IdeaError: No approval or reason, an unknown outcome, the idea is not at
                SYNTHESIZED or not progressing, IG1 already passed, or the experiment loops
                are used up.
        """
        _need(approval_id, "the Owner's IG1 approval")
        _need(reason, "a reason")
        if outcome not in lifecycle.DECISIONS:
            raise IdeaError(f"unknown IG1 outcome {outcome!r}")
        with self._write():
            idea = self._progressing(idea_id)
            if idea.state != "SYNTHESIZED":
                raise IdeaError(f"IG1 is decided at SYNTHESIZED, not {idea.state}")
            if self.gate_status(idea.id, lifecycle.DIRECTION_GATE) == "passed":
                raise IdeaError(f"IG1 already passed for {idea.id}")
            if outcome == "experiment" and idea.experiment_loops >= lifecycle.MAX_EXPERIMENT_LOOPS:
                raise IdeaError(f"{idea.id} used its experiment loops: go, pivot, park or kill")
            target = lifecycle.DECISIONS[outcome]
            status = {"go": "passed", "experiment": "pending", "pivot": "pending"}
            self._gate(
                idea.id, lifecycle.DIRECTION_GATE, status.get(outcome, "failed"), approval_id
            )
            column = {"experiment": "experiment_loops", "pivot": "pivots"}.get(outcome)
            if column:
                self.conn.execute(
                    f"UPDATE ideas SET {column} = {column} + 1 WHERE id = ?", (idea.id,)
                )
            if outcome == "park":
                self.conn.execute(
                    "UPDATE ideas SET parked_from = ? WHERE id = ?", (idea.state, idea.id)
                )
            self._move(idea, f"ig1:{outcome}", target, owner_ref=approval_id, reason=reason)
            return target

    def record_readiness(self, idea_id: str, scores: dict[str, int]) -> rubric.Readiness:
        """Store IDEA-1's rubric scores after a ``go`` (16.3 I7, 16.6) and return the verdict.

        Args:
            idea_id: The idea; at SYNTHESIZED with IG1 passed.
            scores: One score per ``rubric.DIMENSIONS``.

        Returns:
            The verdict on the stored assumptions.

        Raises:
            IdeaError: The idea is not progressing, not at SYNTHESIZED, or IG1 has not passed.
        """  # noqa: DOC502 RubricError from rubric.check_scores
        with self._write():
            idea = self._progressing(idea_id)
            if idea.state != "SYNTHESIZED" or (
                self.gate_status(idea.id, lifecycle.DIRECTION_GATE) != "passed"
            ):
                raise IdeaError(f"{idea.id} is scored after an IG1 go, at SYNTHESIZED")
            checked = rubric.check_scores(scores)
            verdict = rubric.readiness(checked, self.assumptions(idea.id))
            self.conn.execute(
                "UPDATE ideas SET readiness_json = ?, updated = ? WHERE id = ?",
                (json.dumps(checked), self.now(), idea.id),
            )
            return verdict

    def approve_handoff(self, idea_id: str, *, approval_id: str, evidence_path: str) -> None:
        """Pass G1 (scope and handoff) and mark the idea APPROVED_FOR_DEV (16.3 I8).

        Args:
            idea_id: The idea; at READY_FOR_REVIEW.
            approval_id: The Owner's class P approval.
            evidence_path: The stored ``handoff.yaml``, inside the idea's folder.

        Raises:
            IdeaError: No approval, the idea is not at READY_FOR_REVIEW or not progressing,
                the evidence is outside its folder, or the rubric does not pass.
        """
        _need(approval_id, "the Owner's G1 approval")
        with self._write():
            idea = self._progressing(idea_id)
            if idea.state != "READY_FOR_REVIEW":
                raise IdeaError(f"G1 is approved at READY_FOR_REVIEW, not {idea.state}")
            _need_evidence(idea, evidence_path)
            verdict = rubric.readiness(idea.readiness or {}, self.assumptions(idea.id))
            if not verdict.passes:
                raise IdeaError(f"{idea.id} is not ready: " + "; ".join(verdict.reasons))
            self._gate(idea.id, lifecycle.HANDOFF_GATE, "passed", approval_id, evidence_path)
            self._move(
                idea, "g1", "APPROVED_FOR_DEV", owner_ref=approval_id, evidence_path=evidence_path
            )

    def send_back(self, idea_id: str, *, owner_ref: str, reason: str) -> None:
        """The Owner declines G1: the idea returns to SYNTHESIZED to rework its package.

        IG1 stays passed; the scores stay, and IDEA-1 can re-score before the next review.

        Args:
            idea_id: The idea; at READY_FOR_REVIEW.
            owner_ref: The Owner's message.
            reason: What to change; not blank.

        Raises:
            IdeaError: No reference or reason, or the idea is not at READY_FOR_REVIEW.
        """
        _need(owner_ref, "the Owner's reference")
        _need(reason, "a reason")
        with self._write():
            idea = self._progressing(idea_id)
            if idea.state != "READY_FOR_REVIEW":
                raise IdeaError(f"only an idea at READY_FOR_REVIEW is sent back, not {idea.state}")
            self._gate(idea.id, lifecycle.HANDOFF_GATE, "failed", owner_ref)
            self._move(idea, "g1:declined", "SYNTHESIZED", owner_ref=owner_ref, reason=reason)

    def park(self, idea_id: str, *, owner_ref: str, reason: str) -> None:
        """Shelve an open idea from any state; ``resume`` returns it there.

        Args:
            idea_id: The idea.
            owner_ref: The Owner's message.
            reason: Why; not blank.

        Raises:
            IdeaError: No reference or reason, or the idea is closed, parked or withdrawn.
        """
        _need(owner_ref, "the Owner's reference")
        _need(reason, "a reason")
        with self._write():
            idea = self._open(idea_id)
            if idea.state == "PARKED":
                raise IdeaError(f"{idea.id} is already parked")
            self.conn.execute(
                "UPDATE ideas SET parked_from = ? WHERE id = ?", (idea.state, idea.id)
            )
            self._move(idea, "park", "PARKED", owner_ref=owner_ref, reason=reason)

    def resume(self, idea_id: str, *, owner_ref: str) -> str:
        """Return a parked idea to the state it was parked from.

        Args:
            idea_id: The idea; PARKED.
            owner_ref: The Owner's message.

        Returns:
            The state it returns to.

        Raises:
            IdeaError: No reference, the idea is not parked, or it is withdrawn.
        """
        _need(owner_ref, "the Owner's reference")
        with self._write():
            idea = self._open(idea_id)
            if idea.state != "PARKED" or idea.parked_from is None:
                raise IdeaError(f"{idea.id} is not parked")
            target = idea.parked_from
            self.conn.execute("UPDATE ideas SET parked_from = NULL WHERE id = ?", (idea.id,))
            self._move(idea, "resume", target, owner_ref=owner_ref)
            return target

    def kill(self, idea_id: str, *, owner_ref: str, reason: str) -> None:
        """Stop an open idea for good (16.7 rule 1: the kill criteria go in ``reason``).

        Args:
            idea_id: The idea.
            owner_ref: The Owner's message.
            reason: Why; not blank.

        Raises:
            IdeaError: No reference or reason, or the idea is closed or withdrawn.
        """  # noqa: DOC502 raised by _need and _open
        _need(owner_ref, "the Owner's reference")
        _need(reason, "a reason")
        with self._write():
            idea = self._open(idea_id)
            self._move(idea, "kill", "KILLED", owner_ref=owner_ref, reason=reason)

    def set_data_class(self, idea_id: str, data_class: str, *, cloud: bool, owner_ref: str) -> None:
        """Set the idea's data class and cloud policy (16.3 I0, 16.9).

        Before the Owner's CAPTURED confirmation any class may be set; after it, only the same
        or a higher one. ``restricted`` never has cloud.

        Args:
            idea_id: The idea.
            data_class: One of ``lifecycle.DATA_CLASSES``.
            cloud: Whether cloud models may be used for it.
            owner_ref: The Owner's message.

        Raises:
            IdeaError: No reference, an unknown class, cloud for restricted, a lowered class
                after confirmation, or the idea is closed or withdrawn.
        """
        _need(owner_ref, "the Owner's reference")
        if data_class not in lifecycle.DATA_CLASSES:
            raise IdeaError(f"unknown data class {data_class!r}")
        if data_class == "restricted" and cloud:
            raise IdeaError("a restricted idea runs on local models only")
        with self._write():
            idea = self._open(idea_id)
            if lifecycle.lowers(idea.data_class, data_class) and self._class_confirmed(idea.id):
                raise IdeaError(f"{idea.id}'s confirmed data class cannot be lowered")
            self.conn.execute(
                "UPDATE ideas SET data_class = ?, cloud = ?, updated = ? WHERE id = ?",
                (data_class, int(cloud), self.now(), idea.id),
            )
            reason = f"{idea.data_class} -> {data_class}, cloud {'on' if cloud else 'off'}"
            self._event(idea, "data_class", idea.state, owner_ref=owner_ref, reason=reason)

    def accept_risk(self, assumption_id: str, *, approval_id: str) -> None:
        """Record the Owner's written acceptance of an assumption below the required grade.

        Args:
            assumption_id: The assumption.
            approval_id: The Owner's approval.

        Raises:
            IdeaError: No approval, or its idea is closed or withdrawn.
            KeyError: No such assumption.
        """  # noqa: DOC503 IdeaError raised by _need and _open
        _need(approval_id, "the Owner's approval")
        with self._write():
            row = self.conn.execute(
                "SELECT idea_id FROM assumptions WHERE id = ?", (assumption_id,)
            ).fetchone()
            if row is None:
                raise KeyError(assumption_id)
            idea = self._open(row["idea_id"])
            self.conn.execute(
                "UPDATE assumptions SET accepted_by_owner = 1 WHERE id = ?", (assumption_id,)
            )
            self._event(
                idea, "accept_risk", idea.state, owner_ref=approval_id, reason=assumption_id
            )

    # Helpers -------------------------------------------------------------------------------

    def _open(self, idea_id: str) -> Idea:
        """The idea, refused when closed or withdrawn (inside a transaction).

        Args:
            idea_id: The idea.

        Raises:
            IdeaError: The idea is closed or withdrawn.
        """  # noqa: DOC201 DOC502 KeyError from get
        idea = self.get(idea_id)
        if idea.state in lifecycle.CLOSED:
            raise IdeaError(f"{idea.id} is {idea.state}")
        if idea.withdrawn:
            raise IdeaError(f"{idea.id} is withdrawn")
        return idea

    def _progressing(self, idea_id: str) -> Idea:
        """The idea, refused unless it is open, not parked and not paused.

        Args:
            idea_id: The idea.

        Raises:
            IdeaError: The idea is parked or paused.
        """  # noqa: DOC201 DOC502 IdeaError and KeyError from _open
        idea = self._open(idea_id)
        if idea.state == "PARKED":
            raise IdeaError(f"{idea.id} is parked")
        if idea.paused:
            raise IdeaError(f"{idea.id} is paused")
        return idea

    def _class_confirmed(self, idea_id: str) -> bool:
        """Whether the Owner ever confirmed the idea at CAPTURED (and so its data class)."""
        row = self.conn.execute(
            "SELECT 1 FROM idea_events WHERE idea_id = ? AND action = 'confirm' "
            "AND to_state = 'CAPTURED'",
            (idea_id,),
        ).fetchone()
        return row is not None or self.get(idea_id).state != "CAPTURED"

    def _move(self, idea: Idea, action: str, target: str, **event: str | None) -> None:
        """Set the idea's state and log the move (inside a transaction)."""
        self.conn.execute(
            "UPDATE ideas SET state = ?, updated = ? WHERE id = ?", (target, self.now(), idea.id)
        )
        self._event(idea, action, target, **event)

    def _event(self, idea: Idea, action: str, target: str, **fields: str | None) -> None:
        """Append an ``idea_events`` row (inside a transaction)."""
        self.conn.execute(
            "INSERT INTO idea_events (id, idea_id, action, from_state, to_state, owner_ref, "
            "evidence_path, reason, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"IE-{secrets.token_hex(4).upper()}",
                idea.id,
                action,
                idea.state,
                target,
                fields.get("owner_ref"),
                fields.get("evidence_path"),
                (fields.get("reason") or "").strip(),
                self.now(),
            ),
        )

    def _gate(
        self, idea_id: str, gate: str, status: str, approval: str, evidence: str | None = None
    ) -> None:
        """Insert an idea ``gates`` row (inside a transaction)."""
        self.conn.execute(
            "INSERT INTO gates (id, idea_id, gate, status, approval_id, evidence_path) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (f"GT-{secrets.token_hex(4).upper()}", idea_id, gate, status, approval, evidence),
        )


def _need(value: str, what: str) -> None:
    """Refuse a blank required value.

    Args:
        value: The value.
        what: What it is, for the message.

    Raises:
        IdeaError: ``value`` is empty or whitespace.
    """
    if not value or not value.strip():
        raise IdeaError(f"{what} is required")


def _need_evidence(idea: Idea, evidence_path: str) -> None:
    """Refuse evidence outside the idea's folder.

    Args:
        idea: The idea.
        evidence_path: The stored file's path.

    Raises:
        IdeaError: The path is outside ``docs/product/ideas/<slug>/``.
    """
    if not lifecycle.evidence_in_folder(idea.slug, evidence_path):
        folder = lifecycle.IDEA_FOLDER.format(slug=idea.slug)
        raise IdeaError(f"evidence must be stored under {folder}")


def _idea(row: sqlite3.Row) -> Idea:
    """An ``Idea`` from an ``ideas`` row."""
    scores = row["readiness_json"]
    return Idea(
        id=row["id"],
        slug=row["slug"],
        title=row["title"],
        summary=row["summary"],
        state=row["state"],
        data_class=row["data_class"],
        cloud=bool(row["cloud"]),
        paused=bool(row["paused"]),
        withdrawn=bool(row["withdrawn"]),
        thread_id=row["thread_id"],
        parked_from=row["parked_from"],
        experiment_loops=int(row["experiment_loops"]),
        pivots=int(row["pivots"]),
        readiness=None if scores is None else dict(json.loads(scores)),
        created=row["created"],
        updated=row["updated"],
    )
