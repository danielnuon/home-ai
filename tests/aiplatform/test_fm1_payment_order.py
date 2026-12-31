"""Tests for payment candidate ordering with equidistant ties and edge cases.

Verifies candidate_ids produces deterministic results across all permutations
of synthetic payments, handles equidistant ties correctly, and rejects
duplicate ids even when filtering would remove them.
"""

from datetime import date

import pytest

from aiplatform.personal.payment_candidates import BillDue, Payment, candidate_ids

# ---------------------------------------------------------------------------
# Equidistant ties with a due date
# ---------------------------------------------------------------------------


class TestEquidistantTies:
    """Equidistant ties around a due date with an ineligible row."""

    def test_fixed_expected_tuple(self) -> None:
        """Five payments with equidistant ties yield a deterministic tuple."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))

        # p_a: 1 day before due date (gap=1)
        p_a = Payment(
            id="p_a",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        # p_b: 1 day after due date (gap=1) — equidistant with p_a
        p_b = Payment(
            id="p_b",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 16),
            matched=False,
            linked=False,
        )
        # p_c: 5 days before (gap=5, within WINDOW_DAYS=15)
        p_c = Payment(
            id="p_c",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 10),
            matched=False,
            linked=False,
        )
        # p_d: 5 days after (gap=5, within WINDOW_DAYS=15)
        p_d = Payment(
            id="p_d",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 20),
            matched=False,
            linked=False,
        )
        # p_e: ineligible — matched=True
        p_e = Payment(
            id="p_e",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 15),
            matched=True,
            linked=False,
        )

        expected = ("p_a", "p_b", "p_c", "p_d")

        # List input
        assert candidate_ids(bill, [p_a, p_b, p_c, p_d, p_e]) == expected
        # Reversed list
        assert candidate_ids(bill, [p_e, p_d, p_c, p_b, p_a]) == expected

        # Generator input
        def gen() -> Payment:
            yield p_c
            yield p_a
            yield p_e
            yield p_d
            yield p_b

        assert candidate_ids(bill, gen()) == expected
        # Shuffled list
        assert candidate_ids(bill, [p_d, p_a, p_e, p_c, p_b]) == expected


# ---------------------------------------------------------------------------
# No due date
# ---------------------------------------------------------------------------


class TestNoDueDate:
    """Bills without a due date sort by payment day then id."""

    def test_fixed_expected_tuple_no_due(self) -> None:
        """Payments without a due date are sorted by day then id."""
        bill = BillDue(principal="alice", cents=500, due=None)

        p1 = Payment(
            id="p1",
            principal="alice",
            cents=-500,
            day=date(2025, 1, 1),
            matched=False,
            linked=False,
        )
        p2 = Payment(
            id="p2",
            principal="alice",
            cents=-500,
            day=date(2025, 1, 1),
            matched=False,
            linked=False,
        )
        p3 = Payment(
            id="p3",
            principal="alice",
            cents=-500,
            day=date(2025, 1, 2),
            matched=False,
            linked=False,
        )
        p4 = Payment(
            id="p4",
            principal="alice",
            cents=-500,
            day=date(2025, 1, 3),
            matched=False,
            linked=False,
        )
        # p5: ineligible — wrong cents (off by one)
        p5 = Payment(
            id="p5",
            principal="alice",
            cents=-501,
            day=date(2025, 1, 1),
            matched=False,
            linked=False,
        )

        expected = ("p1", "p2", "p3", "p4")

        assert candidate_ids(bill, [p1, p2, p3, p4, p5]) == expected

        # Generator input
        def gen() -> Payment:
            yield p5
            yield p3
            yield p1
            yield p4
            yield p2

        assert candidate_ids(bill, gen()) == expected
        # Reversed list
        assert candidate_ids(bill, [p5, p4, p3, p2, p1]) == expected


# ---------------------------------------------------------------------------
# One-cent amount precision
# ---------------------------------------------------------------------------


class TestAmountPrecision:
    """Amounts must match exactly down to one cent."""

    def test_exact_cent_match(self) -> None:
        """Exact opposite cents match."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        assert candidate_ids(bill, [p]) == ("p1",)

    def test_off_by_one_cent_no_match(self) -> None:
        """Cents differing by one cent is not a match."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p = Payment(
            id="p1",
            principal="alice",
            cents=-999,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        assert candidate_ids(bill, [p]) == ()

    def test_off_by_one_cent_higher_no_match(self) -> None:
        """Cents differing by one cent the other way is not a match."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p = Payment(
            id="p1",
            principal="alice",
            cents=-1001,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        assert candidate_ids(bill, [p]) == ()

    def test_same_sign_no_match(self) -> None:
        """Same sign cents does not match."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p = Payment(
            id="p1",
            principal="alice",
            cents=1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        assert candidate_ids(bill, [p]) == ()


# ---------------------------------------------------------------------------
# Duplicate id raises ValueError even when filtered
# ---------------------------------------------------------------------------


class TestDuplicateIds:
    """Repeated payment ids raise ValueError even when filtering removes them."""

    def test_duplicate_when_one_filtered(self) -> None:
        """Duplicate id raises ValueError even if one instance is ineligible."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p1 = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )
        # Same id but matched=True — would be filtered, but still duplicate
        p1_dup = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=True,
            linked=False,
        )

        with pytest.raises(ValueError, match="Duplicate"):
            candidate_ids(bill, [p1, p1_dup])

    def test_duplicate_in_generator(self) -> None:
        """Duplicate id in generator raises ValueError."""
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

    def test_duplicate_both_eligible(self) -> None:
        """Duplicate id raises ValueError when both instances are eligible."""
        bill = BillDue(principal="alice", cents=1000, due=date(2025, 1, 15))
        p1 = Payment(
            id="p1",
            principal="alice",
            cents=-1000,
            day=date(2025, 1, 14),
            matched=False,
            linked=False,
        )

        with pytest.raises(ValueError, match="Duplicate"):
            candidate_ids(bill, [p1, p1])
