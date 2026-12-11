"""Tests for Outbox.get."""

import sqlite3

import pytest

from aiplatform.personal.send_path import Outbox, OutgoingMail

MAIL = OutgoingMail(
    account="icloud", principal="owner", to=("pat@example.org",), subject="Hi", body="Hello."
)


@pytest.fixture
def outbox() -> Outbox:
    """An outbox over an in-memory database with a fixed clock."""
    return Outbox(sqlite3.connect(":memory:", isolation_level=None), lambda: 5.0)


def test_get_returns_mail_and_kept_status(outbox: Outbox) -> None:
    """get(keep(MAIL)) returns (MAIL, 'kept')."""
    digest = outbox.keep(MAIL)
    mail, status = outbox.get(digest)
    assert mail == MAIL
    assert status == "kept"


def test_get_returns_sending_status_after_claim(outbox: Outbox) -> None:
    """After claim(digest, 'ap_1'), the status is 'sending'."""
    digest = outbox.keep(MAIL)
    outbox.claim(digest, "ap_1")
    mail, status = outbox.get(digest)
    assert mail == MAIL
    assert status == "sending"


def test_get_raises_keyerror_for_unknown_hash(outbox: Outbox) -> None:
    """A hash never kept raises KeyError."""
    with pytest.raises(KeyError):
        outbox.get("nonexistent")


def test_get_raises_keyerror_for_empty_hash(outbox: Outbox) -> None:
    """get('') raises KeyError."""
    with pytest.raises(KeyError):
        outbox.get("")


def test_get_returns_mail_with_cc_bcc_and_attachment(outbox: Outbox) -> None:
    """A mail with cc, bcc and one attachment reads back equal (tuples)."""
    mail = OutgoingMail(
        account="icloud",
        principal="owner",
        to=("pat@example.org",),
        subject="Hi",
        body="Hello.",
        cc=("cc@example.org",),
        bcc=("bcc@example.org",),
        attachments=(("a.pdf", "1" * 64),),
    )
    digest = outbox.keep(mail)
    got, status = outbox.get(digest)
    assert got == mail
    assert status == "kept"


def test_get_raises_keyerror_for_sql_injection_attempt(outbox: Outbox) -> None:
    r"""get('x' OR '1'='1') raises KeyError while MAIL is kept."""
    outbox.keep(MAIL)
    with pytest.raises(KeyError):
        outbox.get("x' OR '1'='1")
