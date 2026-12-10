"""Tests for ReviewRequests.create and ReviewRequests.get (rr1)."""

import re
import sqlite3

import pytest

from aiplatform.development.review_requests import ReviewError, ReviewRequests
from aiplatform.task_store.store import migrate

A = "a" * 40
B = "b" * 40
C = "c" * 40

ID_RE = re.compile(r"^RR-[0-9A-F]{8}$")


@pytest.fixture
def conn() -> sqlite3.Connection:
    """An in-memory, migrated tasks.db in autocommit mode."""
    c = sqlite3.connect(":memory:", isolation_level=None)
    c.execute("PRAGMA foreign_keys = ON")
    migrate(c)
    return c


def test_create_returns_valid_id(conn: sqlite3.Connection) -> None:
    """A successful create returns an id matching the RR-HEX8 pattern."""
    rr = ReviewRequests(conn)
    diff = b"diff content"
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rid = rr.create("myrepo", A, B, diff, work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    assert ID_RE.match(rid)


def test_create_stores_diff_sha256_and_status_open(conn: sqlite3.Connection) -> None:
    """A created request stores the correct diff hash and open status."""
    from aiplatform.development.review_requests import diff_sha256

    rr = ReviewRequests(conn)
    diff = b"diff content"
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, B, diff, work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    row = conn.execute("SELECT diff_sha256, status FROM review_requests").fetchone()
    assert row["diff_sha256"] == diff_sha256(diff)
    assert row["status"] == "open"


def test_get_unknown_id_raises_keyerror(conn: sqlite3.Connection) -> None:
    """Getting a non-existent request id raises KeyError."""
    rr = ReviewRequests(conn)
    with pytest.raises(KeyError):
        rr.get("RR-00000000")


def test_create_neither_owner_raises(conn: sqlite3.Connection) -> None:
    """Creating with neither work_item_id nor finding_id raises ReviewError."""
    rr = ReviewRequests(conn)
    with pytest.raises(ReviewError):
        rr.create("myrepo", A, B, b"diff")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_both_owners_raises(conn: sqlite3.Connection) -> None:
    """Creating with both work_item_id and finding_id raises ReviewError."""
    rr = ReviewRequests(conn)
    with pytest.raises(ReviewError):
        rr.create("myrepo", A, B, b"diff", work_item_id="WI-1", finding_id="F-1")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_abbreviated_commit_raises(conn: sqlite3.Connection) -> None:
    """Creating with an abbreviated commit raises ReviewError."""
    rr = ReviewRequests(conn)
    with pytest.raises(ReviewError):
        rr.create("myrepo", "abc123", B, b"diff", work_item_id="WI-1")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_uppercase_commit_raises(conn: sqlite3.Connection) -> None:
    """Creating with an uppercase hex commit raises ReviewError."""
    rr = ReviewRequests(conn)
    with pytest.raises(ReviewError):
        rr.create("myrepo", A.upper(), B, b"diff", work_item_id="WI-1")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_equal_commits_raises(conn: sqlite3.Connection) -> None:
    """Creating with equal base and head commits raises ReviewError."""
    rr = ReviewRequests(conn)
    with pytest.raises(ReviewError):
        rr.create("myrepo", A, A, b"diff", work_item_id="WI-1")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_empty_diff_raises(conn: sqlite3.Connection) -> None:
    """Creating with an empty diff raises ReviewError."""
    rr = ReviewRequests(conn)
    with pytest.raises(ReviewError):
        rr.create("myrepo", A, B, b"", work_item_id="WI-1")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_supersedes_open_and_approved(conn: sqlite3.Connection) -> None:
    """A second create for the same repo and work item supersedes earlier open/approved rows."""
    rr = ReviewRequests(conn)
    diff1 = b"diff1"
    diff2 = b"diff2"
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, B, diff1, work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    conn.execute("UPDATE review_requests SET status = 'approved' WHERE status = 'open'")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, C, diff2, work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    rows = conn.execute("SELECT status FROM review_requests ORDER BY rowid").fetchall()
    assert rows[0]["status"] == "superseded"
    assert rows[1]["status"] == "open"


def test_create_does_not_touch_merged_or_closed(conn: sqlite3.Connection) -> None:
    """A second create does not supersede earlier merged or closed rows."""
    rr = ReviewRequests(conn)
    diff1 = b"diff1"
    diff2 = b"diff2"
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, B, diff1, work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    conn.execute("UPDATE review_requests SET status = 'merged' WHERE status = 'open'")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, C, diff2, work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    rows = conn.execute("SELECT status FROM review_requests ORDER BY rowid").fetchall()
    assert rows[0]["status"] == "merged"
    assert rows[1]["status"] == "open"


def test_create_does_not_touch_other_repo_or_work_item(conn: sqlite3.Connection) -> None:
    """A second create does not affect rows from another repo or work item."""
    rr = ReviewRequests(conn)
    diff1 = b"diff1"
    diff2 = b"diff2"
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, B, diff1, work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("otherrepo", A, C, diff2, work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, C, diff2, work_item_id="WI-2")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    rows = conn.execute("SELECT status FROM review_requests ORDER BY rowid").fetchall()
    assert all(r["status"] == "open" for r in rows)


def test_create_supersedes_by_finding_id(conn: sqlite3.Connection) -> None:
    """A second create for the same repo and finding supersedes earlier open/approved rows."""
    rr = ReviewRequests(conn)
    diff1 = b"diff1"
    diff2 = b"diff2"
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, B, diff1, finding_id="F-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    conn.execute("UPDATE review_requests SET status = 'approved' WHERE status = 'open'")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, C, diff2, finding_id="F-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    rows = conn.execute("SELECT status FROM review_requests ORDER BY rowid").fetchall()
    assert rows[0]["status"] == "superseded"
    assert rows[1]["status"] == "open"


def test_create_39_hex_digits_raises(conn: sqlite3.Connection) -> None:
    """A commit with 39 hex digits raises ReviewError."""
    rr = ReviewRequests(conn)
    short = "a" * 39
    with pytest.raises(ReviewError):
        rr.create("myrepo", short, B, b"diff", work_item_id="WI-1")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_41_hex_digits_raises(conn: sqlite3.Connection) -> None:
    """A commit with 41 hex digits raises ReviewError."""
    rr = ReviewRequests(conn)
    long_ = "a" * 41
    with pytest.raises(ReviewError):
        rr.create("myrepo", long_, B, b"diff", work_item_id="WI-1")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_G_in_commit_raises(conn: sqlite3.Connection) -> None:
    """A commit containing 'G' raises ReviewError."""
    rr = ReviewRequests(conn)
    bad = "a" * 39 + "G"
    with pytest.raises(ReviewError):
        rr.create("myrepo", bad, B, b"diff", work_item_id="WI-1")
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 0


def test_create_one_byte_diff_allowed(conn: sqlite3.Connection) -> None:
    r"""A diff of one byte b'\n' is allowed."""
    rr = ReviewRequests(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rid = rr.create("myrepo", A, B, b"\n", work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    assert ID_RE.match(rid)
    row = conn.execute("SELECT status FROM review_requests").fetchone()
    assert row["status"] == "open"
