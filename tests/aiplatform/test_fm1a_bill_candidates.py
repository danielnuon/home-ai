"""Tests for payment_candidates.candidate_ids."""

from datetime import date

import pytest

from aiplatform.personal.payment_candidates import BillDue, Payment, candidate_ids


class TestCandidateIds:
    """Offline tests for candidate_ids covering edge cases."""

    def test_empty_principal(self) -> None:
        """Principal is empty → no candidates."""
        bill = BillDue(principal="", cents=1000, due=date(2025, 1, 15))
        result = candidate_ids(bill, [])
        assert result == ()

    def test_zero_cents(self) -> None:
        """Cents is zero → no candidates."""
        bill = BillDue(principal="alice", cents=0, due=date(2025, 1, 15))
        result = candidate_ids(bill, [])
        assert result == ()

    def test_negative_cents(self) -> None:
        """Negative cents → no candidates."""
        bill = BillDue(principal="alice", cents=-500, due=date(2025, 1, 15))
        result = candidate_ids(bill, [])
        assert result == ()

    def test_wrong_direction(self) -> None:
        """Payment cents same sign as bill → no candidates."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        pay = Payment(
            id="p1",
            principal="alice",
            cents=1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [pay])
        assert result == ()

    def test_other_principal(self) -> None:
        """Payment principal differs → no candidates."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        pay = Payment(
            id="p1",
            principal="bob",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [pay])
        assert result == ()

    def test_matched_payment_excluded(self) -> None:
        """Matched payment is not a candidate."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        pay = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=True,
            linked=False,
        )
        result = candidate_ids(bill, [pay])
        assert result == ()

    def test_linked_payment_excluded(self) -> None:
        """Linked payment is not a candidate."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        pay = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=True,
        )
        result = candidate_ids(bill, [pay])
        assert result == ()

    def test_exact_window_edge(self) -> None:
        """Payment exactly WINDOW_DAYS away is included."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        pay = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2024, 12, 31),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [pay])
        assert result == ("p1",)

    def test_one_day_outside_window(self) -> None:
        """Payment one day beyond WINDOW_DAYS is excluded."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        pay = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2024, 12, 30),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [pay])
        assert result == ()

    def test_both_edges_of_window(self) -> None:
        """Both boundary payments within WINDOW_DAYS are included."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p1 = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2024, 12, 31),
            matched=False,
            linked=False,
        )
        p2 = Payment(
            id="p2",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 30),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [p1, p2])
        assert result == ("p1", "p2")

    def test_tied_candidates_ordered_by_id(self) -> None:
        """Two payments with same day-gap sorted by id."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p1 = Payment(
            id="p_b",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        p2 = Payment(
            id="p_a",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [p1, p2])
        assert result == ("p_a", "p_b")

    def test_no_due_date_ordered_by_day_then_id(self) -> None:
        """Without due date, order by payment day then id."""
        bill = BillDue(principal="alice", cents=1000, due=None)
        p1 = Payment(
            id="p2",
            principal="alice",
            cents=-1000,
            day=date(2026, 1, 1),
            matched=False,
            linked=False,
        )
        p2 = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 1),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [p1, p2])
        assert result == ("p1", "p2")

    def test_no_due_across_years(self) -> None:
        """Bill without due date spans different years."""
        bill = BillDue(principal="alice", cents=500, due=None)
        p1 = Payment(
            id="p3",
            principal="alice",
            cents=-500,
            day=date(2027, 6, 1),
            matched=False,
            linked=False,
        )
        p2 = Payment(
            id="p1",
            principal="alice",
            cents=-500,
            day=date(2025, 1, 30),
            matched=False,
            linked=False,
        )
        p3 = Payment(
            id="p2",
            principal="alice",
            cents=-500,
            day=date(2026, 9, 1),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [p1, p2, p3])
        assert result == ("p1", "p2", "p3")

    def test_duplicate_id_raises_value_error(self) -> None:
        """A repeated payment id in the iterator raises ValueError."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p1 = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )

        def gen() -> Payment:
            yield p1
            yield p1

        with pytest.raises(ValueError, match="Duplicate"):
            candidate_ids(bill, gen())

    def test_no_due_no_window_filter(self) -> None:
        """Without due date, all matching payments included regardless of gap."""
        bill = BillDue(principal="alice", cents=1000, due=None)
        far = Payment(
            id="far",
            principal="alice",
            cents=-1000,
            day=date(2030, 1, 1),
            matched=False,
            linked=False,
        )
        near = Payment(
            id="near",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        result = candidate_ids(bill, [far, near])
        assert result == ("near", "far")
