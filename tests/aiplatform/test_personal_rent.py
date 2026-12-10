"""Tests for rent_statement (spec 20.9 rental, 25.2; decision 232)."""

import sqlite3

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.rent import RentError, rent_statement
from tests.aiplatform.restricted_world import lease, ledger, world


def _oracle(conn, lease_id, through):
    """Plain-Python oracle for rent_statement.

    Returns (charged_cents, paid_cents, charged_sources, paid_sources).
    """
    rows = conn.execute(
        "SELECT id, kind, amount_cents FROM rent_ledger WHERE lease_id = ? AND period <= ?",
        (lease_id, through),
    ).fetchall()
    charged_cents = 0
    paid_cents = 0
    charged_sources = []
    paid_sources = []
    for r in rows:
        source = f"rent_ledger:{r['id']}"
        if r["kind"] in ("charge", "late_fee"):
            charged_cents += r["amount_cents"]
            charged_sources.append(source)
        elif r["kind"] in ("payment", "credit"):
            paid_cents += r["amount_cents"]
            paid_sources.append(source)
    charged_sources.sort()
    paid_sources.sort()
    return charged_cents, paid_cents, tuple(charged_sources), tuple(paid_sources)


class TestMomLease:
    """Test 1: Lease for mom with charges, payments, late fee, credit."""

    def test_mom_lease(self):
        """Mom lease: charges, late fee, payment, credit."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        lease_ref = lease(r, "mom")
        ledger(r, lease_ref, "2026-10", "charge", 150000)
        ledger(r, lease_ref, "2026-10", "late_fee", 5000)
        ledger(r, lease_ref, "2026-11", "charge", 150000)
        ledger(r, lease_ref, "2026-10", "payment", 100000)
        ledger(r, lease_ref, "2026-11", "credit", 25000)

        stmt = rent_statement(r.conn, lease_ref, "2026-11")

        assert stmt.charged.cents == 305000
        assert stmt.charged.label == "Rent charged through 2026-11"
        assert stmt.charged.formula == "sum of 3 charges"
        assert stmt.charged.principal == "mom"
        assert len(stmt.charged.sources) == 3

        assert stmt.paid.cents == 125000
        assert stmt.paid.label == "Rent paid through 2026-11"
        assert stmt.paid.formula == "sum of 2 payments and credits"
        assert stmt.paid.principal == "mom"
        assert len(stmt.paid.sources) == 2

        assert stmt.balance.cents == 180000
        assert stmt.balance.label == "Rent balance through 2026-11"
        assert stmt.balance.formula == "charged minus paid"
        assert stmt.balance.principal == "mom"

        all_sources = sorted(set(stmt.charged.sources) | set(stmt.paid.sources))
        assert stmt.balance.sources == tuple(all_sources)
        for s in stmt.balance.sources:
            assert s.startswith("rent_ledger:")

        for fig in (stmt.charged, stmt.paid, stmt.balance):
            assert fig.principal == "mom"


class TestThroughBoundary:
    """Test 2: through boundary leaves out or includes rows."""

    def test_through_boundary(self):
        """through='2026-10' excludes 2026-11; '2026-11' includes it."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        lease_ref = lease(r, "mom")
        ledger(r, lease_ref, "2026-10", "charge", 150000)
        ledger(r, lease_ref, "2026-11", "charge", 150000)

        stmt_oct = rent_statement(r.conn, lease_ref, "2026-10")
        assert stmt_oct.charged.cents == 150000
        assert stmt_oct.charged.formula == "sum of 1 charges"
        assert len(stmt_oct.charged.sources) == 1

        stmt_nov = rent_statement(r.conn, lease_ref, "2026-11")
        assert stmt_nov.charged.cents == 300000
        assert stmt_nov.charged.formula == "sum of 2 charges"
        assert len(stmt_nov.charged.sources) == 2


class TestDepositRows:
    """Test 3: deposit and deposit_return rows change nothing."""

    def test_deposit_no_effect(self):
        """Deposit rows are excluded from charged and paid."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        lease_ref = lease(r, "mom")
        ledger(r, lease_ref, "2026-10", "charge", 150000)
        ledger(r, lease_ref, "2026-10", "deposit", 300000)
        ledger(r, lease_ref, "2026-10", "deposit_return", 300000)

        stmt = rent_statement(r.conn, lease_ref, "2026-10")
        assert stmt.charged.cents == 150000
        assert stmt.paid.cents == 0
        assert stmt.balance.cents == 150000
        for s in stmt.balance.sources:
            assert "deposit" not in s


class TestOverpaid:
    """Test 4: Overpaid lease: balance negative."""

    def test_overpaid(self):
        """Paid exceeds charged, balance is negative."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        lease_ref = lease(r, "mom")
        ledger(r, lease_ref, "2026-10", "charge", 100000)
        ledger(r, lease_ref, "2026-10", "payment", 150000)

        stmt = rent_statement(r.conn, lease_ref, "2026-10")
        assert stmt.charged.cents == 100000
        assert stmt.paid.cents == 150000
        assert stmt.balance.cents == -50000


class TestEmptyLease:
    """Test 5: A lease with no rows: three zero figures."""

    def test_empty_lease(self):
        """Empty lease yields zero figures with no sources."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        lease_ref = lease(r, "mom")

        stmt = rent_statement(r.conn, lease_ref, "2026-10")
        assert stmt.charged.cents == 0
        assert stmt.charged.formula == "sum of 0 charges"
        assert stmt.charged.sources == ()
        assert stmt.paid.cents == 0
        assert stmt.paid.formula == "sum of 0 payments and credits"
        assert stmt.paid.sources == ()
        assert stmt.balance.cents == 0
        assert stmt.balance.formula == "charged minus paid"
        assert stmt.balance.sources == ()


class TestTwoLeases:
    """Test 6: Two leases: rows of one never count for the other."""

    def test_two_leases(self):
        """Rows for one lease do not appear in the other."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        l1 = lease(r, "mom")
        l2 = lease(r, "dad")
        ledger(r, l1, "2026-10", "charge", 150000)
        ledger(r, l2, "2026-10", "charge", 200000)

        stmt1 = rent_statement(r.conn, l1, "2026-10")
        assert stmt1.charged.cents == 150000
        assert stmt1.charged.principal == "mom"

        stmt2 = rent_statement(r.conn, l2, "2026-10")
        assert stmt2.charged.cents == 200000
        assert stmt2.charged.principal == "dad"


class TestUnknownLease:
    """Test 7: Unknown lease id raises RentError."""

    def test_unknown_lease(self):
        """Nonexistent lease raises RentError."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(RentError):
            rent_statement(r.conn, "nonexistent", "2026-10")


class TestPrincipalSeparation:
    """Test 8: Principal separation via database trigger."""

    def test_principal_separation(self):
        """Lease for me on mom's unit raises IntegrityError."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        r.insert(
            "units",
            {"principal": "mom", "name": "Unit B", "address": "2 Main St"},
            actor="owner",
        )
        with pytest.raises(sqlite3.IntegrityError):
            r.insert(
                "leases",
                {
                    "unit_id": "unit_b",
                    "principal": "me",
                    "start": "2026-01-01",
                    "rent_cents": 100000,
                },
                actor="owner",
            )


class TestHypothesis:
    """Test 9: Hypothesis-based property test with up to 25 rows."""

    @given(
        st.integers(min_value=1, max_value=25),
        st.integers(min_value=1, max_value=12),
        st.integers(min_value=1, max_value=12),
    )
    @settings(max_examples=100)
    def test_rent_statement_hypothesis(self, n_rows, start_month, end_month):
        """Compare rent_statement with a plain-Python oracle."""
        r = world()
        r.conn.execute("PRAGMA foreign_keys = ON")
        lease_ref = lease(r, "mom")

        kinds = (
            "charge",
            "late_fee",
            "payment",
            "credit",
            "deposit",
            "deposit_return",
        )
        row_data = []
        for i in range(n_rows):
            period_month = ((start_month - 1 + i) % 12) + 1
            period = f"2026-{period_month:02d}"
            kind = kinds[i % len(kinds)]
            cents = (i + 1) * 1000
            row_id = ledger(r, lease_ref, period, kind, cents)
            row_data.append((row_id, kind, cents, period))

        through_month = ((start_month - 1 + n_rows // 2) % 12) + 1
        through = f"2026-{through_month:02d}"

        stmt = rent_statement(r.conn, lease_ref, through)

        oracle_charged, oracle_paid, oracle_charged_src, oracle_paid_src = _oracle(
            r.conn,
            lease_ref,
            through,
        )

        assert stmt.charged.cents == oracle_charged
        assert stmt.paid.cents == oracle_paid
        assert stmt.balance.cents == oracle_charged - oracle_paid
        assert stmt.charged.principal == "mom"
        assert stmt.paid.principal == "mom"
        assert stmt.balance.principal == "mom"

        assert stmt.charged.sources == tuple(sorted(oracle_charged_src))
        assert stmt.paid.sources == tuple(sorted(oracle_paid_src))
        all_src = sorted(set(oracle_charged_src) | set(oracle_paid_src))
        assert stmt.balance.sources == tuple(all_src)
