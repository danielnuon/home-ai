"""Tests for the weekly review's four queries (spec 20.13)."""

import datetime as dt
import sqlite3

import pytest

from aiplatform.personal import weekly
from aiplatform.personal.brief import Item
from aiplatform.personal.store import Records, migrate

TODAY = dt.date(2026, 12, 13)


def day(offset: int) -> str:
    """The date ``offset`` days from TODAY, as stored (with a time part)."""
    return (TODAY + dt.timedelta(days=offset)).isoformat() + "T09:00:00Z"


@pytest.fixture
def conn() -> sqlite3.Connection:
    """A migrated in-memory personal.db with principals me (self) and mom (parent)."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    migrate(db)
    db.execute("INSERT INTO principals VALUES ('me', 'Me', 'self', NULL)")
    db.execute("INSERT INTO principals VALUES ('mom', 'Mom', 'parent', NULL)")
    return db


def _insert_case(
    conn: sqlite3.Connection,
    cid: str,
    title: str,
    status: str,
    updated: str,
) -> None:
    """Insert a case row."""
    conn.execute(
        "INSERT INTO cases "
        "(id, domain, principal, title, status, due, next_action, "
        "source, expected_amount, links_json, thread_id, created, updated) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            cid,
            "legal",
            "me",
            title,
            status,
            None,
            None,
            "owner",
            None,
            "{}",
            None,
            updated,
            updated,
        ),
    )


def _insert_lead(
    conn: sqlite3.Connection,
    lid: str,
    name: str,
    status: str,
) -> None:
    """Insert a lead row."""
    conn.execute(
        "INSERT INTO leads "
        "(id, domain, principal, name, contact_id, status, notes, "
        "created, updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (lid, "business", "me", name, None, status, None, day(0), day(0)),
    )


class TestStaleCases:
    """Tests for stale_cases."""

    def test_stale_case_updated_14_days_ago(self, conn: sqlite3.Connection) -> None:
        """An open case updated day(-14) is stale (the cutoff is inclusive)."""
        _insert_case(conn, "c1", "Old case", "open", day(-14))
        items = weekly.stale_cases(conn, TODAY)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "Old case"
        assert items[0].when == day(-14)
        assert items[0].ref == "c1"
        assert items[0].domain == "legal"

    def test_not_stale_case_updated_13_days_ago(self, conn: sqlite3.Connection) -> None:
        """One updated day(-13) is not stale."""
        _insert_case(conn, "c2", "Recent case", "open", day(-13))
        items = weekly.stale_cases(conn, TODAY)
        assert len(items) == 0

    def test_done_case_not_stale(self, conn: sqlite3.Connection) -> None:
        """A done case updated day(-30) is not stale."""
        _insert_case(conn, "c3", "Done case", "done", day(-30))
        items = weekly.stale_cases(conn, TODAY)
        assert len(items) == 0

    def test_cancelled_case_not_stale(self, conn: sqlite3.Connection) -> None:
        """A cancelled case updated day(-30) is not stale."""
        _insert_case(conn, "c4", "Cancelled case", "cancelled", day(-30))
        items = weekly.stale_cases(conn, TODAY)
        assert len(items) == 0

    def test_waiting_on_third_party_stale(self, conn: sqlite3.Connection) -> None:
        """A waiting_on_third_party case updated day(-20) is stale."""
        _insert_case(conn, "c5", "Waiting case", "waiting_on_third_party", day(-20))
        items = weekly.stale_cases(conn, TODAY)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "Waiting case"


class TestRenewals:
    """Tests for renewals."""

    def test_asset_warranty_ends_30_days(self, conn: sqlite3.Connection) -> None:
        """An asset with warranty_end day(30) is in."""
        conn.execute(
            "INSERT INTO assets "
            "(id, domain, principal, kind, name, details_json, "
            "warranty_end, odometer) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("a1", "home", "me", "appliance", "Fridge", "{}", day(30), None),
        )
        items = weekly.renewals(conn, TODAY)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "Fridge warranty ends"
        assert items[0].when == day(30)

    def test_asset_warranty_ends_minus_30_days(self, conn: sqlite3.Connection) -> None:
        """An asset with warranty_end day(-30) is in."""
        conn.execute(
            "INSERT INTO assets "
            "(id, domain, principal, kind, name, details_json, "
            "warranty_end, odometer) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("a2", "home", "me", "appliance", "Washer", "{}", day(-30), None),
        )
        items = weekly.renewals(conn, TODAY)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "Washer warranty ends"
        assert items[0].when == day(-30)

    def test_asset_warranty_ends_31_days_out(self, conn: sqlite3.Connection) -> None:
        """An asset with warranty_end day(31) is out."""
        conn.execute(
            "INSERT INTO assets "
            "(id, domain, principal, kind, name, details_json, "
            "warranty_end, odometer) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("a3", "home", "me", "appliance", "Oven", "{}", day(31), None),
        )
        items = weekly.renewals(conn, TODAY)
        assert len(items) == 0

    def test_asset_warranty_ends_minus_31_days_out(self, conn: sqlite3.Connection) -> None:
        """An asset with warranty_end day(-31) is out."""
        conn.execute(
            "INSERT INTO assets "
            "(id, domain, principal, kind, name, details_json, "
            "warranty_end, odometer) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("a4", "home", "me", "appliance", "Microwave", "{}", day(-31), None),
        )
        items = weekly.renewals(conn, TODAY)
        assert len(items) == 0

    def test_asset_null_warranty_end_out(self, conn: sqlite3.Connection) -> None:
        """A NULL warranty_end is out."""
        conn.execute(
            "INSERT INTO assets "
            "(id, domain, principal, kind, name, details_json, "
            "warranty_end, odometer) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("a5", "home", "me", "appliance", "Toaster", "{}", None, None),
        )
        items = weekly.renewals(conn, TODAY)
        assert len(items) == 0

    def test_document_null_kind_expires(self, conn: sqlite3.Connection) -> None:
        """A document with kind NULL and expires day(5) gives title 'Document expires'."""
        conn.execute(
            "INSERT INTO documents "
            "(id, domain, principal, path, sha256, kind, "
            "document_date, expires, extracted_json, case_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("d1", "legal", "me", "/doc/1", "0" * 64, None, None, day(5), "{}", None),
        )
        items = weekly.renewals(conn, TODAY)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "Document expires"
        assert items[0].when == day(5)

    def test_document_passport_expires(self, conn: sqlite3.Connection) -> None:
        """A document with kind 'passport' gives 'passport expires'."""
        conn.execute(
            "INSERT INTO documents "
            "(id, domain, principal, path, sha256, kind, "
            "document_date, expires, extracted_json, case_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("d2", "legal", "me", "/doc/2", "0" * 64, "passport", None, day(5), "{}", None),
        )
        items = weekly.renewals(conn, TODAY)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "passport expires"
        assert items[0].when == day(5)


class TestOpenLeads:
    """Tests for open_leads."""

    def test_new_lead_is_open(self, conn: sqlite3.Connection) -> None:
        """Status 'new' is open."""
        _insert_lead(conn, "l1", "New lead", "new")
        items = weekly.open_leads(conn)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "New lead"

    def test_contacted_lead_is_open(self, conn: sqlite3.Connection) -> None:
        """Status 'Contacted' is open."""
        _insert_lead(conn, "l2", "Contacted lead", "Contacted")
        items = weekly.open_leads(conn)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "Contacted lead"

    @pytest.mark.parametrize("status", ["won", "Lost", "CLOSED"])
    def test_closed_leads_not_open(
        self,
        conn: sqlite3.Connection,
        status: str,
    ) -> None:
        """Statuses 'won', 'Lost' and 'CLOSED' are not open."""
        _insert_lead(conn, "l3", f"Closed {status} lead", status)
        items = weekly.open_leads(conn)
        assert len(items) == 0


class TestRulesToConfirm:
    """Tests for rules_to_confirm."""

    def test_unconfirmed_rule(self, conn: sqlite3.Connection) -> None:
        """A rule with confirmed = 0 gives an item."""
        conn.execute(
            "INSERT INTO rules "
            "(id, kind, match_json, result_json, source, "
            "created, confirmed) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("r1", "routing", "{}", "{}", "owner_correction", day(0), 0),
        )
        items = weekly.rules_to_confirm(conn)
        assert isinstance(items[0], Item)
        assert len(items) == 1
        assert items[0].title == "routing rule from owner_correction"
        assert items[0].when == day(0)
        assert items[0].ref == "r1"

    def test_confirmed_rule_excluded(self, conn: sqlite3.Connection) -> None:
        """A confirmed rule is left out."""
        conn.execute(
            "INSERT INTO rules "
            "(id, kind, match_json, result_json, source, "
            "created, confirmed) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("r2", "categorization", "{}", "{}", "setup", day(0), 1),
        )
        items = weekly.rules_to_confirm(conn)
        assert len(items) == 0


class TestCollectWeekly:
    """Tests for collect_weekly."""

    def test_collect_weekly_empty_db(self, conn: sqlite3.Connection) -> None:
        """On an empty database every section is ()."""
        records = Records(conn)
        review = weekly.collect_weekly(records, TODAY)
        assert review.date == "2026-12-13"
        assert review.stale_cases == ()
        assert review.renewals == ()
        assert review.leads == ()
        assert review.rules_to_confirm == ()
        assert review.budget == weekly.BUDGET_NOT_BUILT

    def test_collect_weekly_sections_sorted(self, conn: sqlite3.Connection) -> None:
        """Sections sorted by when then title."""
        _insert_case(conn, "c1", "Z case", "open", day(-14))
        _insert_case(conn, "c2", "A case", "open", day(-14))
        records = Records(conn)
        review = weekly.collect_weekly(records, TODAY)
        assert len(review.stale_cases) == 2
        assert review.stale_cases[0].title == "A case"
        assert review.stale_cases[1].title == "Z case"


class TestRenderWeekly:
    """Tests for render_weekly."""

    def test_empty_review(self) -> None:
        """An empty review renders exactly the expected Markdown."""
        review = weekly.WeeklyReview(date="2026-12-13")
        result = weekly.render_weekly(review)
        expected = (
            "# Weekly review, 2026-12-13\n"
            "\n"
            "## Stale cases\n"
            "Nothing.\n"
            "\n"
            "## Upcoming renewals\n"
            "Nothing.\n"
            "\n"
            "## Open leads\n"
            "Nothing.\n"
            "\n"
            "## Rules to confirm\n"
            "Nothing.\n"
            "\n"
            "## Budget\n"
            "Budget status is not built yet (spec 20.9).\n"
        )
        assert result == expected

    def test_one_stale_case(self) -> None:
        """A review with one stale case shows the line under Stale cases."""
        review = weekly.WeeklyReview(
            date="2026-12-13",
            stale_cases=(Item("Fix roof", "2026-11-20T09:00:00Z", "c1", None),),
        )
        result = weekly.render_weekly(review)
        assert "- Fix roof (2026-11-20)" in result
        assert "## Upcoming renewals\nNothing." in result
        assert "## Open leads\nNothing." in result
        assert "## Rules to confirm\nNothing." in result

    def test_section_order(self) -> None:
        """Section order follows SECTIONS."""
        review = weekly.WeeklyReview(date="2026-12-13")
        result = weekly.render_weekly(review)
        lines = result.split("\n")
        headings = [i for i in lines if i.startswith("## ")]
        assert headings == [
            "## Stale cases",
            "## Upcoming renewals",
            "## Open leads",
            "## Rules to confirm",
            "## Budget",
        ]

    def test_markdown_escaping_in_titles(self) -> None:
        """Markdown in titles is escaped."""
        review = weekly.WeeklyReview(
            date="2026-12-13",
            leads=(Item("*VIP* lead", "2026-12-10T09:00:00Z", "l1", None),),
        )
        result = weekly.render_weekly(review)
        assert r"\*VIP\* lead" in result

    def test_text_ends_with_one_newline(self) -> None:
        """The text ends with exactly one newline."""
        review = weekly.WeeklyReview(date="2026-12-13")
        result = weekly.render_weekly(review)
        assert result.endswith("\n")
        assert not result.endswith("\n\n")


class TestWeeklySummary:
    """Tests for weekly_summary."""

    def test_empty_summary(self) -> None:
        """Empty gives all zeros."""
        review = weekly.WeeklyReview(date="2026-12-13")
        assert weekly.weekly_summary(review) == (
            "0 stale cases, 0 renewals, 0 leads, 0 rules to confirm"
        )

    def test_one_of_each(self) -> None:
        """One of each gives singular nouns."""
        review = weekly.WeeklyReview(
            date="2026-12-13",
            stale_cases=(Item("Fix roof", "2026-11-20T09:00:00Z", "c1", None),),
            renewals=(Item("Warranty", "2026-12-20T09:00:00Z", "r1", None),),
            leads=(Item("Lead", "2026-12-10T09:00:00Z", "l1", None),),
            rules_to_confirm=(Item("Rule", "2026-12-01T09:00:00Z", "ru1", None),),
        )
        assert weekly.weekly_summary(review) == (
            "1 stale case, 1 renewal, 1 lead, 1 rule to confirm"
        )

    def test_two_stale_three_rules(self) -> None:
        """Two stale cases and three rules."""
        review = weekly.WeeklyReview(
            date="2026-12-13",
            stale_cases=(
                Item("Fix roof", "2026-11-20T09:00:00Z", "c1", None),
                Item("Fix fence", "2026-11-15T09:00:00Z", "c2", None),
            ),
            rules_to_confirm=(
                Item("Rule1", "2026-12-01T09:00:00Z", "ru1", None),
                Item("Rule2", "2026-12-02T09:00:00Z", "ru2", None),
                Item("Rule3", "2026-12-03T09:00:00Z", "ru3", None),
            ),
        )
        assert weekly.weekly_summary(review) == (
            "2 stale cases, 0 renewals, 0 leads, 3 rules to confirm"
        )


# Added in review: boundaries and order the first tests left open.


def test_document_expiry_window_both_ends(conn: sqlite3.Connection) -> None:
    """Document expiries at day(-30) and day(30) are in; day(-31) and day(31) are out."""
    for doc_id, offset in (("d-30", -30), ("d30", 30), ("d-31", -31), ("d31", 31)):
        conn.execute(
            "INSERT INTO documents (id, domain, principal, path, sha256, expires) "
            "VALUES (?, 'legal', 'me', ?, ?, ?)",
            (doc_id, f"/doc/{doc_id}", "0" * 64, day(offset)),
        )
    assert sorted(i.ref for i in weekly.renewals(conn, TODAY)) == ["d-30", "d30"]


def test_collect_sorts_by_when_then_title(conn: sqlite3.Connection) -> None:
    """Sections are ordered by date first, then title."""
    for lead_id, name, updated in (("l1", "Alpha", day(-1)), ("l2", "Zulu", day(-5))):
        conn.execute(
            "INSERT INTO leads (id, principal, name, status, created, updated) "
            "VALUES (?, 'me', ?, 'new', ?, ?)",
            (lead_id, name, updated, updated),
        )
    review = weekly.collect_weekly(Records(conn), TODAY)
    assert [i.title for i in review.leads] == ["Zulu", "Alpha"]


def test_budget_line_is_escaped() -> None:
    """The budget line goes through clean, so Markdown in it is escaped."""
    text = weekly.render_weekly(weekly.WeeklyReview(date="2026-12-13", budget="*over* budget"))
    assert text.endswith("## Budget\n\\*over\\* budget\n")
