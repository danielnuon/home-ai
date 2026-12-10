"""Review requests: the only thing a review gate acts on (spec 17.7, 23.1; decision 235).

A review request pins a change by its base and head commits and the SHA-256 of its diff. A gate
re-hashes the diff it is about to act on and refuses when the head or hash differs (``matches``),
so a change pushed after review is never merged on the old approval. A forge pull request mirrors a
request but carries no authority.
"""

import hashlib
import hmac
import re
import secrets
import sqlite3
from dataclasses import dataclass
from typing import Any

STATUSES: tuple[str, ...] = (
    "open",
    "approved",
    "changes_requested",
    "merged",
    "superseded",
    "closed",
)
"""``review_requests.status`` values."""

TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"approved", "changes_requested", "superseded", "closed"}),
    "changes_requested": frozenset({"superseded", "closed"}),
    "approved": frozenset({"merged", "superseded", "closed"}),
    "merged": frozenset(),
    "superseded": frozenset(),
    "closed": frozenset(),
}
"""Allowed status changes. A fix after ``changes_requested`` is a new request (new head)."""

COMMIT = re.compile(r"^[0-9a-f]{40}$")
"""A full lower-case SHA-1 commit id; abbreviations are refused."""


class ReviewError(ValueError):
    """A request or status change the review rules refuse."""


@dataclass(frozen=True)
class ReviewRequest:
    """One ``review_requests`` row (forge columns left out)."""

    id: str
    work_item_id: str | None
    finding_id: str | None
    repo: str
    base_commit: str
    head_commit: str
    diff_sha256: str
    ci_evidence_path: str | None
    review_path: str | None
    status: str


def diff_sha256(diff: bytes) -> str:
    """The lower-case hex SHA-256 of the diff's exact bytes."""
    return hashlib.sha256(diff).hexdigest()


def matches(request: ReviewRequest, head_commit: str, diff: bytes) -> bool:
    """Whether ``head_commit`` and ``diff`` are exactly the reviewed change.

    The gate calls this with the head it is about to merge and the diff it computed itself, never
    values an agent supplied; the hash compare is constant-time.
    """
    same_head = hmac.compare_digest(head_commit, request.head_commit)
    return same_head and hmac.compare_digest(diff_sha256(diff), request.diff_sha256)


def may_move(old: str, new: str) -> bool:
    """Whether ``TRANSITIONS`` allows ``old`` -> ``new``; unknown statuses are never allowed."""
    return new in TRANSITIONS.get(old, frozenset())


class ReviewRequests:
    """Review requests in ``tasks.db``; the caller passes a migrated connection (autocommit)."""

    def __init__(self, conn: sqlite3.Connection):
        """Keep ``conn`` with ``sqlite3.Row`` rows."""
        conn.row_factory = sqlite3.Row
        self.conn = conn

    def create(  # noqa: PLR0913 one row's columns
        self,
        repo: str,
        base_commit: str,
        head_commit: str,
        diff: bytes,
        *,
        work_item_id: str | None = None,
        finding_id: str | None = None,
        ci_evidence_path: str | None = None,
    ) -> str:
        """Insert an ``open`` request and return its id, ``RR-`` plus 8 upper-case hex digits.

        Exactly one of ``work_item_id`` and ``finding_id`` is given. Both commits match
        ``COMMIT`` and differ. ``diff`` is not empty; its hash is stored with ``diff_sha256``.
        Any earlier request for the same ``repo`` and the same work item (or finding) whose
        status is ``open``, ``approved`` or ``changes_requested`` becomes ``superseded`` in the
        same transaction (``BEGIN IMMEDIATE`` ... ``COMMIT``, ``ROLLBACK`` on error).

        Args:
            repo: The product slug.
            base_commit: Where the change starts.
            head_commit: The reviewed head.
            diff: The exact diff bytes reviewed.
            work_item_id: The work item, for Pipeline B.
            finding_id: The finding, for Pipeline C.
            ci_evidence_path: Where ``make ci`` evidence is stored.

        Returns:
            The new id.

        Raises:
            ReviewError: Neither or both owners, a bad or equal commit, or an empty diff.
        """  # noqa: DOC503 the bare raise re-raises after ROLLBACK
        # Validate exactly one owner
        if (work_item_id is None) == (finding_id is None):
            raise ReviewError("Exactly one of work_item_id and finding_id is required")

        # Validate commits (fullmatch: "$" in COMMIT would accept a trailing newline)
        if not COMMIT.fullmatch(base_commit):
            raise ReviewError(f"Invalid base_commit: {base_commit}")
        if not COMMIT.fullmatch(head_commit):
            raise ReviewError(f"Invalid head_commit: {head_commit}")
        if base_commit == head_commit:
            raise ReviewError("base_commit and head_commit must differ")

        # Validate diff is not empty
        if not diff:
            raise ReviewError("diff must not be empty")

        # Hash the diff
        diff_hash = diff_sha256(diff)

        # A random id: re-requesting the same diff must not collide with or reuse an old row
        new_id = f"RR-{secrets.token_hex(4).upper()}"
        owner_column = "work_item_id" if work_item_id is not None else "finding_id"
        owner = work_item_id if work_item_id is not None else finding_id

        # Supersede earlier live requests and insert the new one in one transaction
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute(
                f"UPDATE review_requests SET status = 'superseded' "
                f"WHERE repo = ? AND {owner_column} = ? "
                "AND status IN ('open', 'approved', 'changes_requested')",
                (repo, owner),
            )
            self._insert(
                new_id,
                repo,
                base_commit,
                head_commit,
                diff_hash,
                ci_evidence_path,
                work_item_id,
                finding_id,
            )
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")
        return new_id

    def _insert(  # noqa: PLR0913, PLR0917 one row's columns
        self,
        new_id: str,
        repo: str,
        base_commit: str,
        head_commit: str,
        diff_hash: str,
        ci_evidence_path: str | None,
        work_item_id: str | None,
        finding_id: str | None,
    ) -> None:
        """Insert an ``open`` row (inside the caller's transaction)."""
        self.conn.execute(
            "INSERT INTO review_requests "
            "(id, work_item_id, finding_id, repo, base_commit, head_commit, diff_sha256, "
            "ci_evidence_path, review_path, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open')",
            (
                new_id,
                work_item_id,
                finding_id,
                repo,
                base_commit,
                head_commit,
                diff_hash,
                ci_evidence_path,
                None,
            ),
        )

    @staticmethod
    def _row(row: Any) -> ReviewRequest:
        """Convert a DB row dict to a ReviewRequest dataclass."""
        return ReviewRequest(
            id=row["id"],
            work_item_id=row["work_item_id"],
            finding_id=row["finding_id"],
            repo=row["repo"],
            base_commit=row["base_commit"],
            head_commit=row["head_commit"],
            diff_sha256=row["diff_sha256"],
            ci_evidence_path=row["ci_evidence_path"],
            review_path=row["review_path"],
            status=row["status"],
        )

    def get(self, request_id: str) -> ReviewRequest:
        """One request.

        Args:
            request_id: The request.

        Returns:
            The request.

        Raises:
            KeyError: No such request.
        """
        row = self.conn.execute(
            "SELECT id, work_item_id, finding_id, repo, base_commit, head_commit, "
            "diff_sha256, ci_evidence_path, review_path, status "
            "FROM review_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if row is None:
            raise KeyError(request_id)
        return self._row(row)

    def for_work_item(self, work_item_id: str) -> list[ReviewRequest]:
        """The work item's requests, oldest first (by ``rowid``); unknown ids give ``[]``."""
        rows = self.conn.execute(
            "SELECT id, work_item_id, finding_id, repo, base_commit, head_commit, "
            "diff_sha256, ci_evidence_path, review_path, status "
            "FROM review_requests WHERE work_item_id = ? ORDER BY rowid",
            (work_item_id,),
        ).fetchall()
        return [self._row(row) for row in rows]

    def set_status(self, request_id: str, status: str, *, review_path: str | None = None) -> None:
        """Move a request to ``status`` when ``may_move`` allows it.

        ``approved`` and ``changes_requested`` need a non-empty ``review_path`` (the
        ``review.md`` with file-and-line evidence, 17.3 D6), which is stored with the status.

        Args:
            request_id: The request.
            status: The new status.
            review_path: The review document; required for a review verdict.

        Raises:
            KeyError: No such request.
            ReviewError: The change is not allowed, or a verdict has no review path.
        """  # noqa: DOC502, DOC503 raised in _set_status; the bare raise re-raises after ROLLBACK
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self._set_status(request_id, status, review_path)
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def _set_status(self, request_id: str, status: str, review_path: str | None) -> None:
        """``set_status``'s checks and write, inside its transaction."""
        row = self.conn.execute(
            "SELECT id, status, review_path FROM review_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if row is None:
            raise KeyError(request_id)

        old_status = row["status"]

        # Check if the move is allowed
        if not may_move(old_status, status):
            raise ReviewError(f"Cannot move from {old_status!r} to {status!r}")

        # approved and changes_requested require a non-empty review_path
        if status in ("approved", "changes_requested") and (
            review_path is None or not review_path.strip()
        ):
            raise ReviewError(f"review_path is required for status {status!r}")

        # Keep the stored review.md when a later move (merged, superseded) names none
        self.conn.execute(
            "UPDATE review_requests SET status = ?, review_path = COALESCE(?, review_path) "
            "WHERE id = ?",
            (status, review_path, request_id),
        )
