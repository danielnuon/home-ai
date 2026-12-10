"""Tests for net_worth (spec 20.9, 25.2)."""

from datetime import date

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.figures import net_worth
from tests.aiplatform.restricted_world import account, balance, world


class TestNetWorth:
    """Tests 1-7 for net_worth."""

    def test_two_accounts_latest_balance(self):
        """Test 1: Two accounts for me with balances on several dates.

        The latest on or before as_of is used per account; cents, label,
        formula (n = 2), sorted sources ("balances:<id>").
        """
        r = world()
        acct1 = account(r, "me", "acct1")
        acct2 = account(r, "me", "acct2")
        balance(r, acct1, "2026-11-01", 10000)
        balance(r, acct1, "2026-11-15", 15000)
        balance(r, acct2, "2026-11-10", 5000)
        balance(r, acct2, "2026-11-20", 8000)

        result = net_worth(r.conn, "me", "2026-11-18")

        # acct1: latest on or before 11-18 is 11-15 -> 15000
        # acct2: latest on or before 11-18 is 11-10 -> 5000
        assert result.cents == 20000  # 15000 + 5000
        assert result.label == "Net worth 2026-11-18"
        assert result.principal == "me"
        assert result.formula == "sum of latest balances of 2 accounts"
        assert len(result.sources) == 2
        assert result.sources == tuple(sorted(result.sources))

    def test_balance_after_ignored_exactly_used(self):
        """Test 2: A balance dated after as_of is ignored; a balance dated exactly as_of is used."""
        r = world()
        acct = account(r, "me", "acct")
        balance(r, acct, "2026-11-01", 10000)
        balance(r, acct, "2026-11-15", 20000)
        balance(r, acct, "2026-11-20", 30000)

        # as_of exactly on a balance date
        result = net_worth(r.conn, "me", "2026-11-15")
        assert result.cents == 20000

        # as_of after the last balance
        result = net_worth(r.conn, "me", "2026-11-25")
        assert result.cents == 30000

        # as_of before any balance
        result = net_worth(r.conn, "me", "2026-10-01")
        assert result.cents == 0
        assert result.sources == ()
        assert result.formula == "sum of latest balances of 0 accounts"

    def test_credit_card_negative(self):
        """Test 3: A credit card balance stored negative lowers the total."""
        r = world()
        acct_checking = account(r, "me", "checking")
        acct_cc = account(r, "me", "credit_card", kind="credit_card")
        balance(r, acct_checking, "2026-11-01", 50000)
        balance(r, acct_cc, "2026-11-01", -15000)

        result = net_worth(r.conn, "me", "2026-11-15")

        assert result.cents == 35000  # 50000 + (-15000)
        assert len(result.sources) == 2

    def test_account_no_balance_left_out(self):
        """Test 4: An account with no balance yet is left out of n."""
        r = world()
        acct1 = account(r, "me", "acct1")
        account(r, "me", "acct2")
        balance(r, acct1, "2026-11-01", 10000)
        # acct2 has no balance

        result = net_worth(r.conn, "me", "2026-11-15")

        assert result.cents == 10000
        assert result.formula == "sum of latest balances of 1 accounts"
        assert len(result.sources) == 1

    def test_no_balances_zero(self):
        """Test 5: No balances at all: zero, no sources, still a valid Figure."""
        r = world()
        account(r, "me", "acct")

        result = net_worth(r.conn, "me", "2026-11-15")

        assert result.cents == 0
        assert result.sources == ()
        assert result.formula == "sum of latest balances of 0 accounts"
        assert result.label == "Net worth 2026-11-15"
        assert result.principal == "me"

    def test_principal_separation(self):
        """Test 6: Mom's balances never count for me."""
        r = world()
        acct_me = account(r, "me", "me_acct")
        acct_mom = account(r, "mom", "mom_acct")
        balance(r, acct_me, "2026-11-01", 10000)
        balance(r, acct_mom, "2026-11-01", 50000)

        result = net_worth(r.conn, "me", "2026-11-15")

        assert result.cents == 10000
        assert result.principal == "me"

    @given(
        st.lists(
            st.tuples(
                st.integers(min_value=1, max_value=3),
                st.lists(
                    st.tuples(
                        st.integers(min_value=1, max_value=28),
                        st.integers(min_value=-100000, max_value=100000).filter(lambda x: x != 0),
                    ),
                    min_size=1,
                    max_size=6,
                ),
            ),
            min_size=1,
            max_size=3,
        ),
        st.integers(min_value=1, max_value=28),
    )
    @settings(max_examples=100)
    def test_hypothesis(self, accounts_data, day):
        """Test 7: Hypothesis-based random testing.

        Up to 3 accounts, each with up to 6 (day, cents) balances in 2026-11;
        as_of a random day; compare with a plain-Python oracle.
        """
        r = world()
        acct_ids = []
        # Build oracle data: for each account, list of (as_of_date, cents)
        oracle_data: list[list[tuple[date, int]]] = []

        for num_accts, acct_balances in accounts_data:
            for _i in range(num_accts):
                acct_id = account(r, "me", f"acct_{len(acct_ids)}")
                acct_ids.append(acct_id)
                acct_oracle: list[tuple[date, int]] = []
                # Ensure unique days per account
                unique_days = sorted(set(d for d, _ in acct_balances))
                for d in unique_days:
                    # Find the last balance for this day (in case of duplicates)
                    cents = [c for dd, c in acct_balances if dd == d][-1]
                    as_of_date = date(2026, 11, d)
                    balance(r, acct_id, as_of_date.isoformat(), cents)
                    acct_oracle.append((as_of_date, cents))
                oracle_data.append(acct_oracle)

        as_of_date = date(2026, 11, day)
        as_of_str = as_of_date.isoformat()

        # Compute expected via oracle
        expected_cents = 0
        for acct_oracle in oracle_data:
            # Find latest balance on or before as_of_date
            valid = [(d, c) for d, c in acct_oracle if d <= as_of_date]
            if valid:
                valid.sort(key=lambda x: x[0], reverse=True)
                expected_cents += valid[0][1]

        result = net_worth(r.conn, "me", as_of_str)
        assert result.cents == expected_cents
