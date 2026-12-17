"""Hypothesis property tests for cash_flow and figure_rows in finance_view."""

from datetime import date

from hypothesis import given, settings
from hypothesis.strategies import integers, lists, sampled_from, tuples

from aiplatform.personal.finance_view import cash_flow, figure_rows
from tests.aiplatform.restricted_world import account, txn, world


def _is_transfer(category: str | None) -> bool:
    """Check if a category is 'Transfer' in any letter case."""
    return category is not None and category.upper() == "TRANSFER"


@given(
    lists(
        tuples(
            sampled_from(("me", "mom")),
            integers(min_value=1, max_value=30),
            integers(min_value=-500000, max_value=500000).filter(lambda x: x != 0),
            sampled_from((None, "Food", "Transfer", "transfer")),
        ),
        min_size=0,
        max_size=12,
    )
)
@settings(max_examples=60, deadline=None)
def test_cash_flow_money_in_out(rxs: list[tuple[str, int, int, str | None]]) -> None:
    """money_in.cents equals sum of me's positive non-transfer amounts.

    money_out.cents equals minus sum of me's negative non-transfer amounts.
    """
    r = world()
    me_acct = account(r, "me", "me-checking")
    mom_acct = account(r, "mom", "mom-checking")

    for owner, day, cents, category in rxs:
        acct_id = me_acct if owner == "me" else mom_acct
        txn(r, acct_id, f"2026-11-{day:02d}", cents, category=category)

    cf = cash_flow(r.conn, "me", "2026-11")

    me_rxs = [(o, d, c, cat) for o, d, c, cat in rxs if o == "me"]

    expected_in = sum(c for _, _, c, cat in me_rxs if c > 0 and not _is_transfer(cat))
    expected_out = sum(-c for _, _, c, cat in me_rxs if c < 0 and not _is_transfer(cat))

    assert cf.money_in.cents == expected_in
    assert cf.money_out.cents == expected_out


@given(
    lists(
        tuples(
            sampled_from(("me", "mom")),
            integers(min_value=1, max_value=30),
            integers(min_value=-500000, max_value=500000).filter(lambda x: x != 0),
            sampled_from((None, "Food", "Transfer", "transfer")),
        ),
        min_size=0,
        max_size=12,
    )
)
@settings(max_examples=60, deadline=None)
def test_cash_flow_sources_sorted_disjoint_me_only(
    rxs: list[tuple[str, int, int, str | None]],
) -> None:
    """money_in.sources and money_out.sources are sorted, disjoint, and name only me's ids."""
    r = world()
    me_acct = account(r, "me", "me-checking")
    mom_acct = account(r, "mom", "mom-checking")

    for owner, day, cents, category in rxs:
        acct_id = me_acct if owner == "me" else mom_acct
        txn(r, acct_id, f"2026-11-{day:02d}", cents, category=category)

    cf = cash_flow(r.conn, "me", "2026-11")

    in_src = cf.money_in.sources
    out_src = cf.money_out.sources

    assert in_src == tuple(sorted(in_src))
    assert out_src == tuple(sorted(out_src))
    assert set(in_src).isdisjoint(set(out_src))

    for s in in_src:
        assert s.startswith("transactions:")
        tid = s[len("transactions:") :]
        row = r.conn.execute(
            "SELECT t.account_id, t.category FROM transactions t "
            "JOIN accounts a ON a.id = t.account_id "
            "WHERE t.id = ?",
            (tid,),
        ).fetchone()
        assert row is not None
        acct_row = r.conn.execute(
            "SELECT principal FROM accounts WHERE id = ?", (row["account_id"],)
        ).fetchone()
        assert acct_row["principal"] == "me"
        cat = row["category"]
        if cat is not None:
            assert cat.upper() != "TRANSFER"

    for s in out_src:
        assert s.startswith("transactions:")
        tid = s[len("transactions:") :]
        row = r.conn.execute(
            "SELECT t.account_id, t.category FROM transactions t "
            "JOIN accounts a ON a.id = t.account_id "
            "WHERE t.id = ?",
            (tid,),
        ).fetchone()
        assert row is not None
        acct_row = r.conn.execute(
            "SELECT principal FROM accounts WHERE id = ?", (row["account_id"],)
        ).fetchone()
        assert acct_row["principal"] == "me"
        cat = row["category"]
        if cat is not None:
            assert cat.upper() != "TRANSFER"


@given(
    lists(
        tuples(
            sampled_from(("me", "mom")),
            integers(min_value=1, max_value=30),
            integers(min_value=-500000, max_value=500000).filter(lambda x: x != 0),
            sampled_from((None, "Food", "Transfer", "transfer")),
        ),
        min_size=0,
        max_size=12,
    )
)
@settings(max_examples=60, deadline=None)
def test_figure_rows_never_raises_and_cents_and_order(
    rxs: list[tuple[str, int, int, str | None]],
) -> None:
    """figure_rows never raises.

    Its .cents equals money_in.cents - money_out.cents, and its row ids are
    exactly the in ids then the out ids.
    """
    r = world()
    me_acct = account(r, "me", "me-checking")
    mom_acct = account(r, "mom", "mom-checking")

    for owner, day, cents, category in rxs:
        acct_id = me_acct if owner == "me" else mom_acct
        txn(r, acct_id, f"2026-11-{day:02d}", cents, category=category)

    cf = cash_flow(r.conn, "me", "2026-11")
    today = date(2026, 12, 10)

    result = figure_rows(r.conn, "me", "cash-2026-11", today)

    assert result is not None
    assert result.cents == cf.money_in.cents - cf.money_out.cents

    in_ids = [s for s in cf.money_in.sources]
    out_ids = [s for s in cf.money_out.sources]
    expected_order = tuple(in_ids + out_ids)

    row_ids = tuple(r.id for r in result.rows)
    assert row_ids == expected_order


@given(
    lists(
        tuples(
            sampled_from(("me", "mom")),
            integers(min_value=1, max_value=30),
            integers(min_value=-500000, max_value=500000).filter(lambda x: x != 0),
            sampled_from((None, "Food", "Transfer", "transfer")),
        ),
        min_size=0,
        max_size=12,
    )
)
@settings(max_examples=60, deadline=None)
def test_outside_month_transactions_dont_affect_november(
    rxs: list[tuple[str, int, int, str | None]],
) -> None:
    """Transactions dated 2026-10-31 or 2026-12-01 never change the 2026-11 figures."""
    r = world()
    me_acct = account(r, "me", "me-checking")
    mom_acct = account(r, "mom", "mom-checking")

    # First, compute baseline with only November transactions
    nov_rxs = [(owner, day, cents, cat) for owner, day, cents, cat in rxs if 1 <= day <= 30]
    for owner, day, cents, category in nov_rxs:
        acct_id = me_acct if owner == "me" else mom_acct
        txn(r, acct_id, f"2026-11-{day:02d}", cents, category=category)

    cf_base = cash_flow(r.conn, "me", "2026-11")

    # Now add transactions on 2026-10-31 and 2026-12-01
    extra_rxs = [(owner, day, cents, cat) for owner, day, cents, cat in rxs if day in {31, 1}]
    for owner, day, cents, category in extra_rxs:
        acct_id = me_acct if owner == "me" else mom_acct
        if day == 31:
            txn(r, acct_id, "2026-10-31", cents, category=category)
        else:
            txn(r, acct_id, "2026-12-01", cents, category=category)

    cf_after = cash_flow(r.conn, "me", "2026-11")

    assert cf_base.money_in.cents == cf_after.money_in.cents
    assert cf_base.money_out.cents == cf_after.money_out.cents
