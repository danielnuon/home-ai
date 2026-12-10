"""Tests for import_states in finance_view."""

import datetime as dt

from aiplatform.personal.finance_view import import_states
from tests.aiplatform.restricted_world import account, world

today = dt.date(2026, 12, 10)


def _insert_batch(
    r,
    account_id: str,
    source_file: str,
    imported: str,
) -> None:
    r.conn.execute(
        "INSERT INTO import_batches "
        "(id, account_id, source_file, source_sha256, format, "
        "rows_read, rows_added, rows_duplicate, imported, actor) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "batch-id",
            account_id,
            source_file,
            "a" * 64,
            "csv",
            0,
            0,
            0,
            imported,
            "import",
        ),
    )


def test_no_batch_waiting():
    """No batch: status is 'waiting', last_imported and last_file are None."""
    r = world()
    account(r, "me", "acct-a")
    states = import_states(r.conn, "me", today)
    assert len(states) == 1
    s = states[0]
    assert s.account_id == "acct-a"
    assert s.status == "waiting"
    assert s.last_imported is None
    assert s.last_file is None


def test_current_status():
    """Batch imported 35 days before today: 'current'."""
    r = world()
    a = account(r, "me", "acct-b")
    _insert_batch(r, a, "nov.csv", "2026-11-05T10:00:00Z")
    states = import_states(r.conn, "me", today)
    assert len(states) == 1
    assert states[0].status == "current"


def test_due_status():
    """Batch imported 36 days before today: 'due'."""
    r = world()
    a = account(r, "me", "acct-c")
    _insert_batch(r, a, "oct.csv", "2026-11-04T10:00:00Z")
    states = import_states(r.conn, "me", today)
    assert len(states) == 1
    assert states[0].status == "due"


def test_two_batches_newer():
    """Two batches: the newer one's imported and source_file."""
    r = world()
    a = account(r, "me", "acct-d")
    r.conn.execute(
        "INSERT INTO import_batches "
        "(id, account_id, source_file, source_sha256, format, "
        "rows_read, rows_added, rows_duplicate, imported, actor) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "batch-1",
            a,
            "nov.csv",
            "a" * 64,
            "csv",
            0,
            0,
            0,
            "2026-11-15T10:00:00Z",
            "import",
        ),
    )
    r.conn.execute(
        "INSERT INTO import_batches "
        "(id, account_id, source_file, source_sha256, format, "
        "rows_read, rows_added, rows_duplicate, imported, actor) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "batch-2",
            a,
            "dec.csv",
            "b" * 64,
            "csv",
            0,
            0,
            0,
            "2026-12-01T10:00:00Z",
            "import",
        ),
    )
    states = import_states(r.conn, "me", today)
    assert len(states) == 1
    s = states[0]
    assert s.last_imported == "2026-12-01T10:00:00Z"
    assert s.last_file == "dec.csv"


def test_institution_and_last4():
    """Institution and last4 come from the account."""
    r = world()
    r.conn.execute(
        "INSERT INTO accounts "
        "(id, domain, principal, institution, type, last4) "
        "VALUES (?, 'finance', 'me', 'MyBank', 'checking', '1234')",
        ("acct-e",),
    )
    states = import_states(r.conn, "me", today)
    assert len(states) == 1
    s = states[0]
    assert s.institution == "MyBank"
    assert s.last4 == "1234"


def test_only_finance_accounts_sorted():
    """Only finance accounts, only the principal's, sorted by id; none gives ()."""
    r = world()
    account(r, "me", "acct-f")
    account(r, "me", "acct-g")
    # investing account should be excluded
    r.conn.execute(
        "INSERT INTO accounts "
        "(id, domain, principal, institution, type) "
        "VALUES (?, 'investing', 'me', 'Broker', 'brokerage')",
        ("acct-i",),
    )
    # another principal's finance account should be excluded
    account(r, "mom", "acct-m")
    states = import_states(r.conn, "me", today)
    assert len(states) == 2
    assert states[0].account_id == "acct-f"
    assert states[1].account_id == "acct-g"


def test_no_finance_accounts():
    """No finance accounts for the principal gives empty tuple."""
    r = world()
    states = import_states(r.conn, "me", today)
    assert states == ()
