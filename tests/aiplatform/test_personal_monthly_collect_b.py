"""Tests for collect in monthly close (spec 20.9, 20.13) — part B."""

import pytest

from aiplatform.personal.monthly import collect
from tests.aiplatform.restricted_world import account, balance, lease, world


@pytest.fixture()
def r():
    """A fresh restricted world."""
    return world()


class TestNetWorthCents:
    """Test 1: net_worth.cents picks the latest balance on or before month_end."""

    def test_net_worth_cents(self, r):
        """Balances 100 on 2026-11-30 and 999 on 2026-12-01 on one account: 100."""
        acct = account(r, "me", "acct-nw")
        balance(r, acct, "2026-11-30", 100)
        balance(r, acct, "2026-12-01", 999)

        close = collect(r.conn, "me", "2026-11")

        assert close.net_worth.cents == 100


class TestRentLeases:
    """Test 2: rent includes only active leases for the principal, ordered by id."""

    def test_rent_active_absent(self, r):
        """Active lease present; future, ended, and other-principal leases absent."""
        # Active lease for "me" (starts 2026-01-01, no end)
        lid_active = lease(r, "me", rent_cents=150000)

        # Lease starting 2026-12-01 (not yet active for November)
        lid_future = lease(r, "me", rent_cents=150000)
        r.update("leases", lid_future, {"start": "2026-12-01", "end": None}, actor="owner")

        # Lease ending 2026-10-31 (already ended)
        lid_ended = lease(r, "me", rent_cents=150000)
        r.update("leases", lid_ended, {"start": "2026-01-01", "end": "2026-10-31"}, actor="owner")

        # Mom's lease (different principal)
        lease(r, "mom", rent_cents=150000)

        close = collect(r.conn, "me", "2026-11")

        assert len(close.rent) == 1
        assert close.rent[0].lease_id == lid_active


class TestEmptyPrincipal:
    """Test 3: a principal with nothing returns empty/zero values."""

    def test_empty_principal(self, r):
        """A principal with nothing: empty tuples, uncategorized 0, net_worth.cents 0."""
        close = collect(r.conn, "dad", "2026-11")

        assert close.missing_statements == ()
        assert close.uncategorized == 0
        assert close.net_worth.cents == 0
