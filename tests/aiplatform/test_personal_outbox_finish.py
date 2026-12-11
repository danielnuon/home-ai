"""Tests for Outbox.finish (decision 241)."""

import sqlite3

import pytest

from aiplatform.personal.send_path import Outbox, OutgoingMail, SendError

MAIL = OutgoingMail(
    account="icloud", principal="owner", to=("pat@example.org",), subject="Hi", body="Hello."
)


@pytest.fixture
def outbox() -> Outbox:
    """An outbox over an in-memory database whose clock reads 7.0."""
    return Outbox(sqlite3.connect(":memory:", isolation_level=None), lambda: 7.0)


def row(outbox: Outbox) -> sqlite3.Row:
    """The single outbox row."""
    return outbox.conn.execute("SELECT * FROM outbox").fetchone()


def test_finish_sent(outbox: Outbox) -> None:
    """Finish with sent sets status, message_id, error None, done_at."""
    digest = outbox.keep(MAIL)
    outbox.claim(digest, "ap_1")
    outbox.finish(digest, "sent", approval_id="ap_1", message_id="m-1", error="")
    r = row(outbox)
    assert r["status"] == "sent"
    assert r["message_id"] == "m-1"
    assert r["error"] is None
    assert r["done_at"] == 7.0


def test_finish_failed(outbox: Outbox) -> None:
    """Finish with failed stores the error message."""
    digest = outbox.keep(MAIL)
    outbox.claim(digest, "ap_1")
    outbox.finish(digest, "failed", approval_id="ap_1", message_id=None, error="boom")
    r = row(outbox)
    assert r["status"] == "failed"
    assert r["message_id"] is None
    assert r["error"] == "boom"
    assert r["done_at"] == 7.0


def test_finish_second_raises(outbox: Outbox) -> None:
    """A second finish after sent raises SendError and leaves the row unchanged."""
    digest = outbox.keep(MAIL)
    outbox.claim(digest, "ap_1")
    outbox.finish(digest, "sent", approval_id="ap_1", message_id="m-1", error="")
    with pytest.raises(SendError):
        outbox.finish(digest, "sent", approval_id="ap_1", message_id="m-2", error="")
    r = row(outbox)
    assert r["status"] == "sent"
    assert r["message_id"] == "m-1"


def test_finish_kept_raises(outbox: Outbox) -> None:
    """A kept copy that was never claimed raises SendError and stays kept."""
    digest = outbox.keep(MAIL)
    with pytest.raises(SendError):
        outbox.finish(digest, "sent", approval_id="ap_1", message_id="m-1", error="")
    r = row(outbox)
    assert r["status"] == "kept"


def test_finish_wrong_approval_raises(outbox: Outbox) -> None:
    """A different approval_id raises SendError and the row stays sending."""
    digest = outbox.keep(MAIL)
    outbox.claim(digest, "ap_1")
    with pytest.raises(SendError):
        outbox.finish(digest, "sent", approval_id="ap_2", message_id="m-1", error="")
    r = row(outbox)
    assert r["status"] == "sending"


@pytest.mark.parametrize("status", ["kept", "sending"])
def test_finish_invalid_status_raises(outbox: Outbox, status: str) -> None:
    """Status kept and sending raise SendError and the row stays."""
    digest = outbox.keep(MAIL)
    if status == "sending":
        outbox.claim(digest, "ap_1")
    with pytest.raises(SendError):
        outbox.finish(digest, status, approval_id="ap_1", message_id="m-1", error="")
    r = row(outbox)
    assert r["status"] == status


def test_finish_unknown_hash_raises(outbox: Outbox) -> None:
    """An unknown hash raises SendError."""
    with pytest.raises(SendError):
        outbox.finish("nonexistent", "sent", approval_id="ap_1", message_id="m-1", error="")


def test_finish_sql_injection_raises(outbox: Outbox) -> None:
    """SQL injection in approval_id raises SendError and the row stays sending."""
    digest = outbox.keep(MAIL)
    outbox.claim(digest, "ap_1")
    with pytest.raises(SendError):
        outbox.finish(
            digest,
            "sent",
            approval_id="ap_1' OR '1'='1",
            message_id="m-1",
            error="",
        )
    r = row(outbox)
    assert r["status"] == "sending"
