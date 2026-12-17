"""Tests for import_holdings in src/aiplatform/personal/finance_holdings."""

import sqlite3

import pytest

from aiplatform.personal.finance_holdings import ParsedHolding, import_holdings
from aiplatform.personal.finance_import import StatementError
from tests.aiplatform.restricted_world import account, world


def _make_holding(
    ticker: str,
    quantity_micro: int,
    cost_basis_cents: int | None = 1000,
    source_row: int = 2,
) -> ParsedHolding:
    return ParsedHolding(
        ticker=ticker,
        quantity_micro=quantity_micro,
        cost_basis_cents=cost_basis_cents,
        source_row=source_row,
    )


def test_two_holdings_returns_two_and_rows_match():
    """Two holdings on 2026-12-01: returns 2; rows read back match input."""
    r = world()
    account(r, "me", "acct-inv", "brokerage")
    r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")

    holdings = (
        _make_holding("AAPL", 1000000),
        _make_holding("GOOG", 500000),
    )
    count = import_holdings(r, "acct-inv", "2026-12-01", holdings, source_file="h.csv", actor="me")
    assert count == 2

    rows = r.conn.execute(
        "SELECT account_id, as_of, ticker, quantity_micro, cost_basis_cents, "
        "source_file, source_row FROM holdings ORDER BY ticker"
    ).fetchall()
    assert len(rows) == 2
    assert rows[0]["account_id"] == "acct-inv"
    assert rows[0]["as_of"] == "2026-12-01"
    assert rows[0]["ticker"] == "AAPL"
    assert rows[0]["quantity_micro"] == 1000000
    assert rows[0]["cost_basis_cents"] == 1000
    assert rows[0]["source_file"] == "h.csv"
    assert rows[0]["source_row"] == 2
    assert rows[1]["ticker"] == "GOOG"
    assert rows[1]["quantity_micro"] == 500000


def test_history_rows_count():
    """Each insert has a history row: count is 2."""
    r = world()
    account(r, "me", "acct-inv", "brokerage")
    r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")

    holdings = (
        _make_holding("AAPL", 1000000),
        _make_holding("GOOG", 500000),
    )
    import_holdings(r, "acct-inv", "2026-12-01", holdings, source_file="h.csv", actor="me")

    count = r.conn.execute(
        "SELECT count(*) FROM record_history WHERE table_name = 'holdings'"
    ).fetchone()[0]
    assert count == 2


def test_duplicate_day_refused():
    """Same account and day again: refused, row count unchanged."""
    r = world()
    account(r, "me", "acct-inv", "brokerage")
    r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")

    holdings = (_make_holding("AAPL", 1000000),)
    import_holdings(r, "acct-inv", "2026-12-01", holdings, source_file="h.csv", actor="me")

    with pytest.raises(StatementError):
        import_holdings(r, "acct-inv", "2026-12-01", holdings, source_file="h2.csv", actor="me")

    count = r.conn.execute("SELECT count(*) FROM holdings").fetchone()[0]
    assert count == 1


def test_another_day_accepted():
    """Another day: accepted."""
    r = world()
    account(r, "me", "acct-inv", "brokerage")
    r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")

    holdings = (_make_holding("AAPL", 1000000),)
    import_holdings(r, "acct-inv", "2026-12-01", holdings, source_file="h.csv", actor="me")

    count = import_holdings(r, "acct-inv", "2026-12-02", holdings, source_file="h.csv", actor="me")
    assert count == 1


def test_unknown_account_refused():
    """Unknown account: refused, nothing written."""
    r = world()
    account(r, "me", "acct-inv", "brokerage")
    r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")

    holdings = (_make_holding("AAPL", 1000000),)
    with pytest.raises(StatementError):
        import_holdings(r, "nonexistent", "2026-12-01", holdings, source_file="h.csv", actor="me")

    count = r.conn.execute("SELECT count(*) FROM holdings").fetchone()[0]
    assert count == 0


def test_finance_account_refused():
    """A 'finance' account: refused, nothing written."""
    r = world()
    account(r, "me", "acct-fin", "checking")

    holdings = (_make_holding("AAPL", 1000000),)
    with pytest.raises(StatementError):
        import_holdings(r, "acct-fin", "2026-12-01", holdings, source_file="h.csv", actor="me")

    count = r.conn.execute("SELECT count(*) FROM holdings").fetchone()[0]
    assert count == 0


def test_invalid_as_of_refused():
    """Invalid as_of values: refused, nothing written."""
    r = world()
    account(r, "me", "acct-inv", "brokerage")
    r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")

    holdings = (_make_holding("AAPL", 1000000),)

    for bad_date in ("2026-13-01", "2026-12-1", "", "2026-02-30", " 2026-12-01", "2026-12-01T00"):
        with pytest.raises(StatementError):
            import_holdings(r, "acct-inv", bad_date, holdings, source_file="h.csv", actor="me")

    count = r.conn.execute("SELECT count(*) FROM holdings").fetchone()[0]
    assert count == 0


def test_all_or_none_on_check_violation():
    """Lower-case ticker CHECK violation: raises and leaves no row."""
    r = world()
    account(r, "me", "acct-inv", "brokerage")
    r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")

    holdings = (
        _make_holding("AAPL", 1000000),
        ParsedHolding(ticker="abc", quantity_micro=500000, cost_basis_cents=1000, source_row=3),
    )
    with pytest.raises(sqlite3.IntegrityError):
        import_holdings(r, "acct-inv", "2026-12-01", holdings, source_file="h.csv", actor="me")

    count = r.conn.execute("SELECT count(*) FROM holdings").fetchone()[0]
    assert count == 0


def test_empty_tuple():
    """Empty tuple: returns 0 and writes nothing; later import of that day still allowed."""
    r = world()
    account(r, "me", "acct-inv", "brokerage")
    r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")

    count = import_holdings(r, "acct-inv", "2026-12-01", (), source_file="h.csv", actor="me")
    assert count == 0

    count = r.conn.execute("SELECT count(*) FROM holdings").fetchone()[0]
    assert count == 0

    # A later import of that day is still allowed
    holdings = (_make_holding("AAPL", 1000000),)
    count = import_holdings(r, "acct-inv", "2026-12-01", holdings, source_file="h.csv", actor="me")
    assert count == 1
