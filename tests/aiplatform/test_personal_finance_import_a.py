"""Tests for finance_import.import_statement (spec 20.9, decision 232)."""

import sqlite3

import pytest

from aiplatform.personal.finance_import import (
    ParsedRow,
    ParsedStatement,
    StatementError,
    import_statement,
)
from tests.aiplatform.restricted_world import account, world


def test_import_three_rows():
    """Import of 3 rows into account(me, a1): counts 3/3/0, three transactions, one batch."""
    r = world()
    account(r, "me", "a1")
    stmt = ParsedStatement(
        rows=(
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),
            ParsedRow(date="2026-11-02", amount_cents=-1200, payee="Lunch", source_row=2),
            ParsedRow(date="2026-11-03", amount_cents=-300, payee="Bus", source_row=3),
        ),
    )
    sha = "a" * 64
    result = import_statement(
        r,
        "a1",
        stmt,
        source_file="stmt.csv",
        source_sha256=sha,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result.rows_read == 3
    assert result.rows_added == 3
    assert result.rows_duplicate == 0
    assert len(result.transaction_ids) == 3

    # Check import_batches row
    batch = r.conn.execute(
        "SELECT * FROM import_batches WHERE id = ?", (result.batch_id,)
    ).fetchone()
    assert batch is not None
    assert batch["rows_read"] == 3
    assert batch["rows_added"] == 3
    assert batch["rows_duplicate"] == 0

    # Check transactions
    txns = r.conn.execute(
        "SELECT * FROM transactions WHERE account_id = 'a1' ORDER BY source_row"
    ).fetchall()
    assert len(txns) == 3
    for txn in txns:
        assert txn["batch_id"] == result.batch_id
        assert txn["fingerprint"] is not None
        assert len(txn["fingerprint"]) == 64
        assert txn["category"] is None

    # Check record_history rows
    history = r.conn.execute(
        "SELECT * FROM record_history WHERE table_name = 'transactions'"
    ).fetchall()
    assert len(history) == 3

    # Check each transaction has one history row
    for txn in txns:
        h = r.conn.execute(
            "SELECT COUNT(*) FROM record_history "
            "WHERE table_name = 'transactions' AND record_id = ?",
            (txn["id"],),
        ).fetchone()[0]
        assert h == 1


def test_duplicate_file_raises():
    """Importing the same file hash twice raises StatementError with 'already imported'."""
    r = world()
    account(r, "me", "a1")
    stmt = ParsedStatement(
        rows=(ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),),
    )
    sha = "a" * 64
    import_statement(
        r,
        "a1",
        stmt,
        source_file="stmt.csv",
        source_sha256=sha,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    # Count before second import
    before = r.conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]

    with pytest.raises(StatementError, match="already imported"):
        import_statement(
            r,
            "a1",
            stmt,
            source_file="stmt.csv",
            source_sha256=sha,
            fmt="csv",
            actor="owner",
            imported="2026-12-10T08:00:00Z",
        )

    # Row counts unchanged
    after = r.conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    assert before == after


def test_unknown_account_raises():
    """Unknown account raises StatementError and writes nothing."""
    r = world()
    account(r, "me", "a1")
    stmt = ParsedStatement(
        rows=(ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),),
    )
    sha = "b" * 64

    with pytest.raises(StatementError, match="unknown account"):
        import_statement(
            r,
            "nope",
            stmt,
            source_file="stmt.csv",
            source_sha256=sha,
            fmt="csv",
            actor="owner",
            imported="2026-12-10T08:00:00Z",
        )

    # Nothing written
    assert r.conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0
    assert r.conn.execute("SELECT COUNT(*) FROM import_batches").fetchone()[0] == 0


def test_bad_format_raises():
    """fmt='pdf' raises StatementError and writes nothing."""
    r = world()
    account(r, "me", "a1")
    stmt = ParsedStatement(
        rows=(ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),),
    )
    sha = "b" * 64

    with pytest.raises(StatementError, match="unsupported format"):
        import_statement(
            r,
            "a1",
            stmt,
            source_file="stmt.csv",
            source_sha256=sha,
            fmt="pdf",
            actor="owner",
            imported="2026-12-10T08:00:00Z",
        )

    # Nothing written
    assert r.conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0
    assert r.conn.execute("SELECT COUNT(*) FROM import_batches").fetchone()[0] == 0


def test_balance_row():
    """A statement with balance_cents and balance_date adds a balances row; duplicate date skips."""
    r = world()
    account(r, "me", "a1")
    stmt = ParsedStatement(
        rows=(ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),),
        balance_cents=5000,
        balance_date="2026-11-30",
    )
    sha = "a" * 64
    import_statement(
        r,
        "a1",
        stmt,
        source_file="stmt.csv",
        source_sha256=sha,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    b = r.conn.execute(
        "SELECT * FROM balances WHERE account_id = 'a1' AND as_of = '2026-11-30'"
    ).fetchone()
    assert b is not None
    assert b["balance_cents"] == 5000

    # Second import with same date adds no second row
    stmt2 = ParsedStatement(
        rows=(ParsedRow(date="2026-11-02", amount_cents=-200, payee="Lunch", source_row=1),),
        balance_cents=4800,
        balance_date="2026-11-30",
    )
    sha2 = "b" * 64
    import_statement(
        r,
        "a1",
        stmt2,
        source_file="stmt2.csv",
        source_sha256=sha2,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    balances = r.conn.execute(
        "SELECT COUNT(*) FROM balances WHERE account_id = 'a1' AND as_of = '2026-11-30'"
    ).fetchone()[0]
    assert balances == 1


def test_atomicity_on_integrity_error():
    """A row with invalid date makes import raise IntegrityError and leaves no batch, no txns."""
    r = world()
    account(r, "me", "a1")
    stmt = ParsedStatement(
        rows=(ParsedRow(date="2026-13-45x", amount_cents=-500, payee="Coffee", source_row=1),),
    )
    sha = "a" * 64

    # Record baseline counts (principals from world() setup)
    before_batches = r.conn.execute("SELECT COUNT(*) FROM import_batches").fetchone()[0]
    before_txns = r.conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    before_history = r.conn.execute("SELECT COUNT(*) FROM record_history").fetchone()[0]

    with pytest.raises(sqlite3.IntegrityError):
        import_statement(
            r,
            "a1",
            stmt,
            source_file="stmt.csv",
            source_sha256=sha,
            fmt="csv",
            actor="owner",
            imported="2026-12-10T08:00:00Z",
        )

    # Nothing written by the import
    assert r.conn.execute("SELECT COUNT(*) FROM import_batches").fetchone()[0] == before_batches
    assert r.conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == before_txns
    assert r.conn.execute("SELECT COUNT(*) FROM record_history").fetchone()[0] == before_history
