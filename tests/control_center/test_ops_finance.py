"""Brain's Finance page from the scheduler daemon's cents (decision 237)."""

import datetime as dt

from control_center.backends.ops import finance

TODAY = dt.date(2026, 12, 10)


def _fig(cents: int) -> dict[str, object]:
    return {"label": "x", "principal": "me", "cents": cents, "formula": "f", "sources": []}


VIEW = {
    "principal": "me",
    "month": "2026-12",
    "day": 10,
    "days_in_month": 31,
    "budget": [
        {"category": "Food", "budget_cents": 50000, "actual": _fig(12350), "remaining_cents": 0}
    ],
    "net_worth": _fig(-123456),
    "net_worth_spark": [100, 149, 150],
    "cash_flow": [{"month": "2026-11", "money_in": _fig(300049), "money_out": _fig(250)}],
    "imports": [
        {
            "account_id": "a1",
            "institution": "Bank",
            "last4": "1234",
            "last_imported": "2026-11-30T10:00:00Z",
            "last_file": "nov.csv",
            "status": "current",
        },
        {
            "account_id": "a2",
            "institution": "Card",
            "last4": None,
            "last_imported": None,
            "last_file": None,
            "status": "waiting",
        },
    ],
}


def test_dollars_round_half_away_from_zero() -> None:
    """Cents become whole dollars here and nowhere else."""
    assert [finance.dollars(c) for c in (0, 49, 50, 149, 150, -50, -149, -150)] == [
        0, 0, 1, 1, 2, -1, -1, -2,
    ]  # fmt: skip
    assert finance.money(-123456) == "-$1,235"
    assert finance.money(100000000) == "$1,000,000"


def test_overview_maps_every_section() -> None:
    """Budget, net worth, cash flow and imports in dollars; bills and mapping stay empty."""
    page = finance.overview("owner", VIEW, TODAY)
    assert (page.month, page.days_elapsed) == ("December", "10 of 31 days")
    line = page.budget[0]
    assert (line.id, line.name, line.spent, line.budget) == ("budget-466f6f64", "Food", 124, 500)
    assert page.net_worth.value == "-$1,235"
    assert page.net_worth.spark == [1.0, 1.0, 2.0]
    flow = page.cash_flow[0]
    assert (flow.id, flow.month, flow.money_in, flow.money_out) == ("cash-2026-11", "Nov", 3000, 3)
    first, second = page.imports
    assert (first.id, first.account, first.status.label) == ("IM-a1", "Bank ••1234", "Current")
    assert first.meta == "Last import 2026-11-30 · nov.csv"
    assert (second.account, second.meta, second.status.label) == (
        "Card",
        "No statement imported yet",
        "Waiting",
    )
    assert page.bills == [] and page.unmapped == []
    assert page.inbox == finance.INBOX


def test_empty_store_is_an_empty_page() -> None:
    """Before the first import: this month, nothing else."""
    page = finance.overview("mom", None, dt.date(2028, 2, 29))
    assert (page.month, page.days_elapsed) == ("February", "29 of 29 days")
    assert page.budget == [] and page.cash_flow == [] and page.imports == []
    assert page.net_worth.value == "$0"


def test_figure_rows_in_dollars() -> None:
    """The total is rounded from exact cents; the formula says rows are rounded."""
    sheet = finance.figure(
        {
            "figure_id": "net-worth",
            "title": "Net worth 2026-12-10",
            "formula": "sum of latest balances of 2 accounts",
            "cents": 100,
            "rows": [
                {
                    "id": "balances:b1",
                    "day": "2026-12-01",
                    "text": "Balance",
                    "account": "Bank",
                    "cents": 50,
                    "category": None,
                },
                {
                    "id": "balances:b2",
                    "day": "2026-12-02",
                    "text": "Balance",
                    "account": "Card",
                    "cents": 50,
                    "category": None,
                },
            ],
            "categories": ["Food"],
        }
    )
    assert sheet.total == 1
    assert [r.amount for r in sheet.rows] == [1, 1]
    assert sheet.formula.endswith("(each row rounded to whole dollars)")
    assert sheet.categories == ["Food"]
