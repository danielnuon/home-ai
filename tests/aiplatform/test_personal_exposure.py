"""Tests for src/aiplatform/personal/exposure.py (spec 7.9, 25.2, decision 232)."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.exposure import (
    Item,
    format_cents,
    level_for,
    render_digest,
    render_item,
)

# ── 1. format_cents ──────────────────────────────────────────────────────────


class TestFormatCents:
    """Tests for format_cents (spec 7.9)."""

    def test_zero(self) -> None:
        """0 → "$0.00"."""
        assert format_cents(0) == "$0.00"

    def test_five(self) -> None:
        """5 → "$0.05"."""
        assert format_cents(5) == "$0.05"

    def test_123456(self) -> None:
        """123456 → "$1,234.56"."""
        assert format_cents(123456) == "$1,234.56"

    def test_negative(self) -> None:
        """-500 → "-$5.00"."""
        assert format_cents(-500) == "-$5.00"

    def test_large(self) -> None:
        """100000000 → "$1,000,000.00"."""
        assert format_cents(100_000_000) == "$1,000,000.00"


# ── 2. level_for ─────────────────────────────────────────────────────────────


class TestLevelFor:
    """Tests for level_for (spec 7.9)."""

    def test_set_level_wins(self) -> None:
        """A set level wins over the default."""
        assert level_for("finance", {"finance": "summary"}) == "summary"

    def test_restricted_domains_default_summary(self) -> None:
        """Each restricted domain defaults to summary."""
        for domain in ("health", "finance", "investing", "taxes", "rental"):
            assert level_for(domain, {}) == "summary"

    def test_home_defaults_full(self) -> None:
        """Unset non-restricted domain defaults to full."""
        assert level_for("home", {}) == "full"


# ── 3. render_item at full ───────────────────────────────────────────────────


class TestRenderItemFull:
    """Tests for render_item at full level (spec 7.9)."""

    def test_all_fields(self) -> None:
        """Title, principal, amount and due all appear."""
        item = Item(
            kind="bill",
            number="42",
            domain="finance",
            principal_name="Alice",
            title="Zebra Water Bill",
            amount_cents=12345,
            due="2025-06-01",
        )
        line = render_item(item, "full")
        assert "Zebra Water Bill" in line
        assert "Alice" in line
        assert "$123.45" in line
        assert "due 2025-06-01" in line

    def test_no_amount_no_stray_comma(self) -> None:
        """Without amount, no stray commas."""
        item = Item(
            kind="bill",
            number="42",
            domain="finance",
            principal_name="Alice",
            title="Zebra Water Bill",
            amount_cents=None,
            due="2025-06-01",
        )
        line = render_item(item, "full")
        assert "Zebra Water Bill" in line
        assert "Alice" in line
        assert "due 2025-06-01" in line
        assert "$" not in line

    def test_no_due_no_stray_comma(self) -> None:
        """Without due, no stray commas."""
        item = Item(
            kind="bill",
            number="42",
            domain="finance",
            principal_name="Alice",
            title="Zebra Water Bill",
            amount_cents=12345,
            due=None,
        )
        line = render_item(item, "full")
        assert "Zebra Water Bill" in line
        assert "Alice" in line
        assert "$123.45" in line
        assert "due" not in line


# ── 4. render_item at summary ────────────────────────────────────────────────


class TestRenderItemSummary:
    """Tests for render_item at summary level (spec 7.9)."""

    def test_kind_capitalized(self) -> None:
        """Kind is capitalized; number, domain label and principal appear."""
        item = Item(
            kind="approval",
            number="42",
            domain="finance",
            principal_name="Alice",
            title="Zebra Water Bill",
            amount_cents=12345,
            due="2025-06-01",
        )
        line = render_item(item, "summary")
        assert "Approval" in line
        assert "42" in line
        assert "Finance" in line
        assert "Alice" in line

    def test_work_item_capitalized(self) -> None:
        """work_item" → "Work item"."""
        item = Item(
            kind="work_item",
            number="42",
            domain="finance",
            principal_name="Alice",
            title="Zebra Water Bill",
            amount_cents=12345,
            due="2025-06-01",
        )
        line = render_item(item, "summary")
        assert "Work item" in line

    def test_no_title(self) -> None:
        """The title does not appear at summary."""
        item = Item(
            kind="approval",
            number="42",
            domain="finance",
            principal_name="Alice",
            title="Zebra Water Bill",
            amount_cents=12345,
            due="2025-06-01",
        )
        line = render_item(item, "summary")
        assert "Zebra Water Bill" not in line

    def test_no_amount(self) -> None:
        """The formatted amount does not appear at summary."""
        item = Item(
            kind="approval",
            number="42",
            domain="finance",
            principal_name="Alice",
            title="Zebra Water Bill",
            amount_cents=12345,
            due="2025-06-01",
        )
        line = render_item(item, "summary")
        assert "$123.45" not in line


# ── 5. render_item at counts ─────────────────────────────────────────────────


class TestRenderItemCounts:
    """Tests for render_item at counts level (spec 7.9)."""

    def test_returns_none(self) -> None:
        """Returns None at counts."""
        item = Item(
            kind="bill",
            number="42",
            domain="finance",
            principal_name="Alice",
            title="Zebra Water Bill",
            amount_cents=12345,
            due="2025-06-01",
        )
        assert render_item(item, "counts") is None


# ── 6. render_digest mixed domains ───────────────────────────────────────────


class TestRenderDigest:
    """Tests for render_digest with mixed domains (spec 7.9)."""

    def test_mixed_domains_order(self) -> None:
        """Mixed domains keep item order for full/summary lines; counts lines come after."""
        items = [
            Item(
                kind="bill",
                number="1",
                domain="finance",
                principal_name="Alice",
                title="Zebra Water Bill",
                amount_cents=12345,
                due="2025-06-01",
            ),
            Item(
                kind="bill",
                number="2",
                domain="rental",
                principal_name="Bob",
                title="Moonlight Rent",
                amount_cents=50000,
                due="2025-07-01",
            ),
            Item(
                kind="bill",
                number="3",
                domain="rental",
                principal_name="Bob",
                title="Sunrise Rent",
                amount_cents=50000,
                due="2025-07-01",
            ),
        ]
        lines = render_digest(items, {"finance": "full", "rental": "counts"})
        # Finance item at full shows title
        assert "Zebra Water Bill" in lines[0]
        # Rental items counted: "Rental: 2 items"
        assert lines[1] == "Rental: 2 items"


# ── 7. Lowering a level changes output at once ───────────────────────────────


class TestLoweringLevel:
    """Tests that lowering a level changes the output at once (Phase 10 exit criterion)."""

    def test_full_then_summary_then_counts(self) -> None:
        """Same items rendered at different levels show title, then not, then only count."""
        items = [
            Item(
                kind="bill",
                number="1",
                domain="finance",
                principal_name="Alice",
                title="Zebra Water Bill",
                amount_cents=12345,
                due="2025-06-01",
            ),
        ]
        # full: title appears
        lines_full = render_digest(items, {"finance": "full"})
        assert "Zebra Water Bill" in lines_full[0]

        # summary: title does not appear
        lines_summary = render_digest(items, {"finance": "summary"})
        assert "Zebra Water Bill" not in lines_summary[0]

        # counts: only a count line
        lines_counts = render_digest(items, {"finance": "counts"})
        assert "Zebra Water Bill" not in lines_counts[0]
        assert lines_counts[0] == "Finance: 1 item"


# ── 8. Default: finance item with no level set ───────────────────────────────


class TestDefaultLevel:
    """Tests for default level behavior (spec 7.9)."""

    def test_finance_no_level(self) -> None:
        """A finance item with no level set never shows its title or amount."""
        items = [
            Item(
                kind="bill",
                number="1",
                domain="finance",
                principal_name="Alice",
                title="Zebra Water Bill",
                amount_cents=12345,
                due="2025-06-01",
            ),
        ]
        # No level set → restricted domain defaults to summary
        lines = render_digest(items, {})
        assert "Zebra Water Bill" not in lines[0]
        assert "$123.45" not in lines[0]


# ── 9. Hypothesis: restricted domain at summary/counts hides title and amount ─


class TestHypothesisRestricted:
    """Hypothesis tests: restricted domain at summary/counts hides title and amount."""

    @given(
        title=st.text(
            alphabet=st.characters(whitelist_categories=("Lu", "Ll")),
            min_size=12,
            max_size=40,
        ),
        amount=st.integers(1, 10**9),
    )
    @settings(max_examples=300)
    def test_summary_hides_title_and_amount(self, title: str, amount: int) -> None:
        """For any title and amount, summary hides both."""
        items = [
            Item(
                kind="bill",
                number="1",
                domain="finance",
                principal_name="Alice",
                title=title,
                amount_cents=amount,
                due="2025-06-01",
            ),
        ]
        lines = render_digest(items, {"finance": "summary"})
        for line in lines:
            assert title not in line
            assert format_cents(amount) not in line

    @given(
        title=st.text(
            alphabet=st.characters(whitelist_categories=("Lu", "Ll")),
            min_size=12,
            max_size=40,
        ),
        amount=st.integers(1, 10**9),
    )
    @settings(max_examples=300)
    def test_counts_hides_title_and_amount(self, title: str, amount: int) -> None:
        """For any title and amount, counts hides both."""
        items = [
            Item(
                kind="bill",
                number="1",
                domain="finance",
                principal_name="Alice",
                title=title,
                amount_cents=amount,
                due="2025-06-01",
            ),
        ]
        lines = render_digest(items, {"finance": "counts"})
        for line in lines:
            assert title not in line
            assert format_cents(amount) not in line


# ── 10. Hypothesis: at full the title always appears ─────────────────────────


class TestHypothesisFull:
    """Hypothesis test: at full the title always appears."""

    @given(
        title=st.text(
            alphabet=st.characters(whitelist_categories=("Lu", "Ll")),
            min_size=12,
            max_size=40,
        ),
        amount=st.integers(1, 10**9),
    )
    @settings(max_examples=300)
    def test_full_always_shows_title(self, title: str, amount: int) -> None:
        """At full, the title always appears."""
        items = [
            Item(
                kind="bill",
                number="1",
                domain="home",
                principal_name="Alice",
                title=title,
                amount_cents=amount,
                due="2025-06-01",
            ),
        ]
        lines = render_digest(items, {})
        for line in lines:
            assert title in line


# ── Edge cases (spec 8.9.6 rule 2) ───────────────────────────────────────────


class TestEdgeCases:
    """Edge cases from spec 8.9.6 rule 2."""

    def test_emoji_title_at_full(self) -> None:
        """T6: emoji title at full is shown as is."""
        item = Item(
            kind="bill",
            number="1",
            domain="home",
            principal_name="Alice",
            title="💧 Zebra Water Bill",
            amount_cents=12345,
            due="2025-06-01",
        )
        line = render_item(item, "full")
        assert "💧 Zebra Water Bill" in line

    def test_discord_markup_not_shown_at_summary(self) -> None:
        """T3: a title containing Discord markup '@everyone' is not shown at summary."""
        item = Item(
            kind="bill",
            number="1",
            domain="finance",
            principal_name="Alice",
            title="@everyone look at this",
            amount_cents=12345,
            due="2025-06-01",
        )
        line = render_item(item, "summary")
        assert "@everyone" not in line
