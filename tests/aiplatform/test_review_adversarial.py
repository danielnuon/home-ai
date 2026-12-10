"""Review requests under the adversarial review of 2026-12-10 (spec 17.7)."""

import sqlite3

import pytest

from aiplatform.development.review_requests import ReviewError, ReviewRequests
from aiplatform.task_store.store import migrate

A, B = "a" * 40, "b" * 40


@pytest.fixture
def rr() -> ReviewRequests:
    """Review requests over an in-memory, migrated tasks.db."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    return ReviewRequests(conn)


def test_same_diff_requested_again_gets_a_new_row(rr: ReviewRequests) -> None:
    """Re-requesting an identical diff supersedes the old row instead of colliding with it."""
    first = rr.create("demo", A, B, b"+x\n", work_item_id="WI-1")
    second = rr.create("demo", A, B, b"+x\n", work_item_id="WI-1")
    assert first != second
    assert rr.get(first).status == "superseded"
    assert rr.get(second).status == "open"


def test_commit_with_trailing_newline_is_refused(rr: ReviewRequests) -> None:
    """A commit id with a trailing newline is not a commit id."""
    with pytest.raises(ReviewError):
        rr.create("demo", A, B + "\n", b"+x\n", work_item_id="WI-1")


def test_merge_keeps_the_review_document(rr: ReviewRequests) -> None:
    """Moving an approved request to merged keeps its review.md path."""
    rid = rr.create("demo", A, B, b"+x\n", work_item_id="WI-1")
    rr.set_status(rid, "approved", review_path="docs/work/WI-1/review.md")
    rr.set_status(rid, "merged")
    assert rr.get(rid).review_path == "docs/work/WI-1/review.md"


def test_a_failed_create_supersedes_nothing(rr: ReviewRequests) -> None:
    """When the insert fails, the earlier request is not left superseded."""
    first = rr.create("demo", A, B, b"+x\n", work_item_id="WI-1")
    rr.conn.execute(
        "CREATE TRIGGER no_insert BEFORE INSERT ON review_requests "
        "BEGIN SELECT RAISE(ABORT, 'refused'); END"
    )
    with pytest.raises(sqlite3.IntegrityError):
        rr.create("demo", A, B, b"+y\n", work_item_id="WI-1")
    assert rr.get(first).status == "open"
    assert not rr.conn.in_transaction
