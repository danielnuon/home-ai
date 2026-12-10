"""Tests for ReviewRequests.set_status (rr3)."""

import sqlite3

import pytest

from aiplatform.development.review_requests import (
    STATUSES,
    TRANSITIONS,
    ReviewError,
    ReviewRequests,
)
from aiplatform.task_store.store import migrate

A = "a" * 40
B = "b" * 40
C = "c" * 40


@pytest.fixture
def conn() -> sqlite3.Connection:
    """An in-memory, migrated tasks.db in autocommit mode."""
    c = sqlite3.connect(":memory:", isolation_level=None)
    c.execute("PRAGMA foreign_keys = ON")
    migrate(c)
    return c


def _create_open_request(conn: sqlite3.Connection) -> str:
    """Create an open review request and return its id."""
    rr = ReviewRequests(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rid = rr.create("myrepo", A, B, b"diff", work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return rid


def _set_status_with_path(rr: ReviewRequests, rid: str, status: str) -> None:
    """Set status, providing review_path when required."""
    if status in ("approved", "changes_requested"):
        rr.set_status(rid, status, review_path="review.md")
    else:
        rr.set_status(rid, status)


def _reach_status(rr: ReviewRequests, rid: str, target: str) -> None:
    """Chain transitions from 'open' to reach the target status."""
    paths = {
        "open": [],
        "approved": ["approved"],
        "changes_requested": ["changes_requested"],
        "merged": ["approved", "merged"],
        "superseded": ["superseded"],
        "closed": ["closed"],
    }
    for step in paths.get(target, []):
        _set_status_with_path(rr, rid, step)


# Part 1: Allowed moves from TRANSITIONS
class TestAllowedMoves:
    """Every allowed transition in TRANSITIONS succeeds and stores the status."""

    @pytest.mark.parametrize(
        "old,new", [(old, new) for old, allowed in TRANSITIONS.items() for new in allowed]
    )
    def test_allowed_move(self, conn: sqlite3.Connection, old: str, new: str) -> None:
        """An allowed transition from TRANSITIONS succeeds and stores the new status."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        # If the old status is not "open", we need to reach it first
        if old != "open":
            _reach_status(rr, rid, old)
        _set_status_with_path(rr, rid, new)
        row = conn.execute("SELECT status FROM review_requests WHERE id = ?", (rid,)).fetchone()
        assert row["status"] == new


# Part 2: Disallowed moves
class TestDisallowedMoves:
    """Every disallowed pair raises ReviewError."""

    @pytest.mark.parametrize(
        "old,new",
        [
            (old, new)
            for old in STATUSES
            for new in STATUSES
            if not (old == new or new in TRANSITIONS.get(old, frozenset()))
        ],
    )
    def test_disallowed_move(self, conn: sqlite3.Connection, old: str, new: str) -> None:
        """A disallowed transition raises ReviewError."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        # If the old status is not "open", we need to reach it first
        if old != "open":
            _reach_status(rr, rid, old)
        with pytest.raises(ReviewError):
            rr.set_status(rid, new)
        # Status should be unchanged
        row = conn.execute("SELECT status FROM review_requests WHERE id = ?", (rid,)).fetchone()
        assert row["status"] == old


# Part 3: Edge cases
class TestEdgeCases:
    """Edge cases: unknown status, same-status move, missing review_path, unknown id."""

    def test_unknown_status_raises(self, conn: sqlite3.Connection) -> None:
        """An unknown status like 'done' raises ReviewError."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        with pytest.raises(ReviewError):
            rr.set_status(rid, "done")

    def test_same_status_move_refused(self, conn: sqlite3.Connection) -> None:
        """Moving open -> open is refused."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        with pytest.raises(ReviewError):
            rr.set_status(rid, "open")
        row = conn.execute("SELECT status FROM review_requests WHERE id = ?", (rid,)).fetchone()
        assert row["status"] == "open"

    def test_approved_without_review_path_raises(self, conn: sqlite3.Connection) -> None:
        """Approved without review_path raises ReviewError."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        with pytest.raises(ReviewError):
            rr.set_status(rid, "approved")

    def test_approved_with_empty_review_path_raises(self, conn: sqlite3.Connection) -> None:
        """Approved with review_path='  ' raises ReviewError."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        with pytest.raises(ReviewError):
            rr.set_status(rid, "approved", review_path="  ")

    def test_changes_requested_without_review_path_raises(self, conn: sqlite3.Connection) -> None:
        """changes_requested without review_path raises ReviewError."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        with pytest.raises(ReviewError):
            rr.set_status(rid, "changes_requested")

    def test_review_path_is_stored(self, conn: sqlite3.Connection) -> None:
        """review_path is stored when setting approved or changes_requested."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        rr.set_status(rid, "approved", review_path="review.md")
        row = conn.execute(
            "SELECT review_path FROM review_requests WHERE id = ?",
            (rid,),
        ).fetchone()
        assert row["review_path"] == "review.md"

    def test_unknown_id_raises_keyerror(self, conn: sqlite3.Connection) -> None:
        """An unknown request id raises KeyError."""
        rr = ReviewRequests(conn)
        with pytest.raises(KeyError):
            rr.set_status("RR-00000000", "approved")

    def test_status_unchanged_after_refused_move(self, conn: sqlite3.Connection) -> None:
        """Status is unchanged after a refused move."""
        rr = ReviewRequests(conn)
        rid = _create_open_request(conn)
        with pytest.raises(ReviewError):
            rr.set_status(rid, "open")
        row = conn.execute("SELECT status FROM review_requests WHERE id = ?", (rid,)).fetchone()
        assert row["status"] == "open"
