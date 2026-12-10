"""Tests for ReviewRequests.for_work_item (rr2)."""

import sqlite3

import pytest

from aiplatform.development.review_requests import ReviewRequests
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


# Part 1: basic unknown-id and ordering tests


def test_unknown_work_item_id_returns_empty_list(conn: sqlite3.Connection) -> None:
    """An unknown work item id returns an empty list."""
    rr = ReviewRequests(conn)
    result = rr.for_work_item("WI-999")
    assert result == []


def test_creation_order_preserved_even_when_ids_differ(conn: sqlite3.Connection) -> None:
    """Requests are returned in creation order, not by id."""
    rr = ReviewRequests(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        # Create three requests; later ones get higher rowid
        rid1 = rr.create("myrepo", A, B, b"diff1", work_item_id="WI-1")
        rid2 = rr.create("myrepo", B, C, b"diff2", work_item_id="WI-1")
        rid3 = rr.create("myrepo", A, C, b"diff3", work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    result = rr.for_work_item("WI-1")
    assert len(result) == 3
    assert result[0].id == rid1
    assert result[1].id == rid2
    assert result[2].id == rid3


# Part 2: superseded and cross-work-item tests


def test_superseded_rows_are_included(conn: sqlite3.Connection) -> None:
    """Superseded requests for the work item are still returned."""
    rr = ReviewRequests(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        # First request will be superseded by the second
        rr.create("myrepo", A, B, b"diff1", work_item_id="WI-1")
        # Second request supersedes the first
        rr.create("myrepo", B, C, b"diff2", work_item_id="WI-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    result = rr.for_work_item("WI-1")
    assert len(result) == 2
    assert result[0].status == "superseded"
    assert result[1].status == "open"


def test_another_work_items_rows_are_excluded(conn: sqlite3.Connection) -> None:
    """Rows belonging to a different work item are not returned."""
    rr = ReviewRequests(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, B, b"diff1", work_item_id="WI-1")
        rr.create("myrepo", B, C, b"diff2", work_item_id="WI-2")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    result = rr.for_work_item("WI-1")
    assert len(result) == 1
    assert result[0].work_item_id == "WI-1"


def test_finding_owned_rows_are_excluded(conn: sqlite3.Connection) -> None:
    """Rows with a finding_id and no work item are not returned."""
    rr = ReviewRequests(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, B, b"diff1", work_item_id="WI-1")
        rr.create("myrepo", B, C, b"diff2", finding_id="F-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    result = rr.for_work_item("WI-1")
    assert len(result) == 1
    assert result[0].work_item_id == "WI-1"
    assert result[0].finding_id is None


# Part 3: edge case - three requests in a row with one finding-owned


def test_three_requests_with_finding_owned_excluded(conn: sqlite3.Connection) -> None:
    """Three requests created in a row; the finding-owned one is excluded."""
    rr = ReviewRequests(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rr.create("myrepo", A, B, b"diff1", work_item_id="WI-1")
        rr.create("myrepo", B, C, b"diff2", work_item_id="WI-1")
        rr.create("myrepo", A, C, b"diff3", finding_id="F-1")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    result = rr.for_work_item("WI-1")
    assert len(result) == 2
    assert result[0].work_item_id == "WI-1"
    assert result[1].work_item_id == "WI-1"
