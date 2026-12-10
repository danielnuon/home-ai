"""Tests for bill matching (spec 20.9, 25.2, decision 232)."""

from aiplatform.personal.bills import expected_cents, match_bills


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


def test_expected_cents() -> None:
    """expected_cents converts dollars to integer cents with half-up rounding."""
    assert expected_cents(45.12) == 4512
    assert expected_cents(0.1) == 10
    assert expected_cents(19.995) == 2000
    assert expected_cents(100) == 10000
    assert expected_cents(-3.5) == -350


def test_match_payment_on_due_date() -> None:
    """A payment within the window for the right principal and amount matches."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct = account(r, "me", "acct-1")
    case_id = bill(r, "me", 45.12, "2026-11-20")
    txn_id = txn(r, acct, "2026-11-18", -4512)

    result = match_bills(r, actor="PO-9")

    assert result.matched == ((case_id, txn_id),)
    assert result.still_open == ()

    case = r.get("cases", case_id)
    assert case["status"] == "done"

    txn_row = r.get("transactions", txn_id)
    assert txn_row["matched_case_id"] == case_id

    # Check history rows exist
    assert len(r.history("cases", case_id)) >= 1
    assert len(r.history("transactions", txn_id)) >= 1


def test_payment_for_other_principal() -> None:
    """A payment for a different principal does not match."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    account(r, "me", "acct-1")
    acct_mom = account(r, "mom", "acct-2")
    case_id = bill(r, "me", 45.12, "2026-11-20")
    txn(r, acct_mom, "2026-11-18", -4512)

    result = match_bills(r, actor="PO-9")

    assert result.matched == ()
    assert result.still_open == (case_id,)


def test_amount_off_by_one_cent() -> None:
    """An amount off by one cent does not match."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct = account(r, "me", "acct-1")
    case_id = bill(r, "me", 45.12, "2026-11-20")
    txn(r, acct, "2026-11-18", -4511)

    result = match_bills(r, actor="PO-9")

    assert result.matched == ()
    assert result.still_open == (case_id,)


def test_date_boundary() -> None:
    """Payments 16 days from due do not match; 15 days do (boundary both sides)."""
    from tests.aiplatform.restricted_world import account, txn, world

    # 16 days from due: not matched
    r = world()
    acct = account(r, "me", "acct-1")
    case_id = bill(r, "me", 45.12, "2026-11-20")
    txn(r, acct, "2026-11-04", -4512)  # 16 days before due

    result = match_bills(r, actor="PO-9")
    assert result.matched == ()
    assert result.still_open == (case_id,)

    # 15 days from due: matched (boundary)
    r2 = world()
    acct2 = account(r2, "me", "acct-1")
    case_id2 = bill(r2, "me", 45.12, "2026-11-20")
    txn_id2 = txn(r2, acct2, "2026-11-05", -4512)  # 15 days before due

    result2 = match_bills(r2, actor="PO-9")
    assert result2.matched == ((case_id2, txn_id2),)

    # 15 days after due: matched (boundary)
    r3 = world()
    acct3 = account(r3, "me", "acct-1")
    case_id3 = bill(r3, "me", 45.12, "2026-11-20")
    txn_id3 = txn(r3, acct3, "2026-12-05", -4512)  # 15 days after due

    result3 = match_bills(r3, actor="PO-9")
    assert result3.matched == ((case_id3, txn_id3),)


def test_running_twice_matches_nothing_new() -> None:
    """Running match_bills a second time matches nothing new."""
    from tests.aiplatform.restricted_world import account, txn, world

    r = world()
    acct = account(r, "me", "acct-1")
    case_id = bill(r, "me", 45.12, "2026-11-20")
    txn_id = txn(r, acct, "2026-11-18", -4512)

    result1 = match_bills(r, actor="PO-9")
    assert result1.matched == ((case_id, txn_id),)

    result2 = match_bills(r, actor="PO-9")
    assert result2.matched == ()
    assert result2.still_open == ()
