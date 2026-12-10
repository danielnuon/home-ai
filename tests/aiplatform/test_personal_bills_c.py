"""Review additions for bill matching order rules (spec 20.9, decision 232)."""

from aiplatform.personal.bills import match_bills
from aiplatform.personal.store import Records
from tests.aiplatform.restricted_world import account, txn, world


def bill(r: Records, dollars: float, due: str | None) -> str:
    """Add an open finance bill for ``me``."""
    values = {"domain": "finance", "principal": "me", "title": "Water bill", "source": "email",
              "expected_amount": dollars, "due": due, "created": "2026-11-01T00:00:00Z",
              "updated": "2026-11-01T00:00:00Z"}  # fmt: skip
    return r.insert("cases", values, actor="PO-9")


def test_equal_distance_tie_goes_to_smaller_id() -> None:
    """Payments the same number of days before and after due: the smaller id wins."""
    r = world()
    account(r, "me", "m1")
    case = bill(r, 10.0, "2026-11-20")
    for tid, day in (("z-before", "2026-11-18"), ("a-after", "2026-11-22")):
        values = {"id": tid, "account_id": "m1", "date": day, "amount_cents": -1000,
                  "payee": "Water", "source_file": "s.csv", "source_row": 2,
                  "fingerprint": tid[0] * 64}  # fmt: skip
        r.insert("transactions", values, actor="import")
    assert match_bills(r, actor="PO-9").matched == ((case, "a-after"),)


def test_bill_without_due_comes_after_dated_bills() -> None:
    """With one payment, a dated bill takes it before a bill with no due date."""
    r = world()
    account(r, "me", "m1")
    undated = bill(r, 10.0, None)
    dated = bill(r, 10.0, "2026-11-20")
    pay = txn(r, "m1", "2026-11-19", -1000)
    result = match_bills(r, actor="PO-9")
    assert result.matched == ((dated, pay),)
    assert result.still_open == (undated,)
