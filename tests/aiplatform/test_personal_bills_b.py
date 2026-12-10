"""Tests for bill matching (spec 20.9, 25.2, decision 232) – part B."""

from aiplatform.personal.bills import match_bills


def bill(r, principal: str, dollars: float, due: str | None) -> str:
    """Insert a finance case for testing."""
    values = {
        "domain": "finance",
        "principal": principal,
        "title": "Water bill",
        "source": "email",
        "expected_amount": dollars,
        "due": due,
        "created": "2026-11-01T00:00:00Z",
        "updated": "2026-11-01T00:00:00Z",
    }
    return r.insert("cases", values, actor="PO-9")


def test_two_candidates_closer_to_due_wins() -> None:
    """Two candidate payments: the one closer to due wins; tie: smaller id."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct = account(r, "me", "acct-1")
    case_id = bill(r, "me", 45.12, "2026-11-20")
    # txn1 is 3 days from due, txn2 is 5 days from due
    txn1_id = txn(r, acct, "2026-11-17", -4512)
    txn2_id = txn(r, acct, "2026-11-15", -4512)

    result = match_bills(r, actor="PO-9")

    assert result.matched == ((case_id, txn1_id),)
    assert result.still_open == ()

    # txn2 should still be unmatched
    txn2 = r.get("transactions", txn2_id)
    assert txn2["matched_case_id"] is None


def test_two_equal_bills_one_payment() -> None:
    """Two equal bills and one payment: the bill earlier in (due, id) order gets it."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct = account(r, "me", "acct-1")
    # Two bills with same amount, different due dates
    case1_id = bill(r, "me", 45.12, "2026-11-15")
    case2_id = bill(r, "me", 45.12, "2026-11-20")
    txn_id = txn(r, acct, "2026-11-18", -4512)

    result = match_bills(r, actor="PO-9")

    # case1 (earlier due) gets the payment
    assert result.matched == ((case1_id, txn_id),)
    assert result.still_open == (case2_id,)

    case2 = r.get("cases", case2_id)
    assert case2["status"] == "open"


def test_bill_without_due_earliest_payment() -> None:
    """A bill without due matches the earliest payment of its amount."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct = account(r, "me", "acct-1")
    case_id = bill(r, "me", 45.12, None)
    # Multiple payments of the same amount; earliest date wins
    txn1_id = txn(r, acct, "2026-11-10", -4512)
    txn2_id = txn(r, acct, "2026-11-05", -4512)

    result = match_bills(r, actor="PO-9")

    # txn2 (earlier date) should match
    assert result.matched == ((case_id, txn2_id),)
    assert result.still_open == ()

    txn1 = r.get("transactions", txn1_id)
    assert txn1["matched_case_id"] is None


def test_done_cancelled_nonfinance_ignored() -> None:
    """Done, cancelled and non-finance cases are never touched."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct = account(r, "me", "acct-1")

    # A done finance case
    done_case = bill(r, "me", 45.12, "2026-11-20")
    r.update("cases", done_case, {"status": "done"}, actor="PO-9")

    # A cancelled finance case
    cancelled_case = bill(r, "me", 45.12, "2026-11-20")
    r.update("cases", cancelled_case, {"status": "cancelled"}, actor="PO-9")

    # A non-finance case
    non_finance_case = r.insert(
        "cases",
        {
            "domain": "housing",
            "principal": "me",
            "title": "Lease",
            "source": "email",
            "expected_amount": 45.12,
            "due": "2026-11-20",
            "created": "2026-11-01T00:00:00Z",
            "updated": "2026-11-01T00:00:00Z",
        },
        actor="PO-9",
    )

    txn_id = txn(r, acct, "2026-11-18", -4512)

    result = match_bills(r, actor="PO-9")

    assert result.matched == ()
    assert result.still_open == ()

    # None of the cases should have been modified
    assert r.get("cases", done_case)["status"] == "done"
    assert r.get("cases", cancelled_case)["status"] == "cancelled"
    assert r.get("cases", non_finance_case)["status"] == "open"

    txn_row = r.get("transactions", txn_id)
    assert txn_row["matched_case_id"] is None


def test_inter_principal_link_payment_ignored() -> None:
    """An inter-principal-linked payment is never used."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct_me = account(r, "me", "acct-1")
    acct_mom = account(r, "mom", "acct-2")
    case_id = bill(r, "me", 45.12, "2026-11-20")

    # Create a transaction on mom's account with positive amount
    txn_mom_id = txn(r, acct_mom, "2026-11-18", 4512)

    # Create a transaction on me's account with negative amount, linked to mom's
    txn_linked_id = txn(r, acct_me, "2026-11-18", -4512)
    r.update(
        "transactions",
        txn_linked_id,
        {"inter_principal_link": txn_mom_id},
        actor="import",
    )

    # Create a valid transaction on me's account (no link)
    txn_valid_id = txn(r, acct_me, "2026-11-18", -4512)

    result = match_bills(r, actor="PO-9")

    # Only the valid (non-linked) transaction should match
    assert result.matched == ((case_id, txn_valid_id),)
    assert result.still_open == ()

    txn_linked = r.get("transactions", txn_linked_id)
    assert txn_linked["matched_case_id"] is None


def test_undo_last_reverts_case_status() -> None:
    """r.undo_last() after a match reverts the case status (newest change first)."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct = account(r, "me", "acct-1")
    case_id = bill(r, "me", 45.12, "2026-11-20")
    txn_id = txn(r, acct, "2026-11-18", -4512)

    result = match_bills(r, actor="PO-9")

    assert result.matched == ((case_id, txn_id),)
    assert r.get("cases", case_id)["status"] == "done"

    # Undo the newest T1 change (the case status update)
    undo_row = r.undo_last()
    assert undo_row is not None
    assert undo_row["table_name"] == "cases"
    assert undo_row["record_id"] == case_id

    # Case should be back to open
    case = r.get("cases", case_id)
    assert case["status"] == "open"

    # The transaction should still be matched (undo only reverted the case)
    txn_row = r.get("transactions", txn_id)
    assert txn_row["matched_case_id"] == case_id
