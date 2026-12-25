"""Weekly review: stale cases and leads from the vault (bv4)."""

import datetime as dt

from aiplatform.personal import vault_source
from aiplatform.personal.weekly import STALE_DAYS, WeeklyReview
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import Note


def _today(offset_days: int = 0) -> dt.date:
    """A fixed reference date plus ``offset_days``."""
    return dt.date(2026, 1, 11) + dt.timedelta(days=offset_days)


def _note(
    rel: str,
    note_type: str,
    title: str,
    area: str | None = None,
    updated: dt.datetime | None = None,
) -> Note:
    """A small helper to build a Note."""
    return Note(
        rel=rel,
        cls=DataClass.INTERNAL,
        type=note_type,
        title=title,
        area=area,
        updated=updated,
    )


def _review() -> WeeklyReview:
    """A minimal weekly review."""
    return WeeklyReview(date="2026-01-11")


class TestStaleCases:
    """Tasks updated exactly STALE_DAYS ago are stale; one day later is not."""

    def test_exactly_stale_days_ago(self) -> None:
        """A task updated exactly STALE_DAYS before today is stale."""
        today = _today()
        updated = dt.datetime(today.year, today.month, today.day, tzinfo=dt.UTC) - dt.timedelta(
            days=STALE_DAYS
        )
        notes = (_note("notes/t.md", "task", "Old task", "home", updated),)
        result = vault_source.review_from_notes(_review(), notes, today)
        assert len(result.stale_cases) == 1
        assert result.stale_cases[0].title == "Old task"
        assert result.stale_cases[0].when == (today - dt.timedelta(days=STALE_DAYS)).isoformat()

    def test_one_day_after_stale(self) -> None:
        """A task updated a day after the stale cutoff is not stale."""
        today = _today()
        updated = dt.datetime(today.year, today.month, today.day, tzinfo=dt.UTC) - dt.timedelta(
            days=STALE_DAYS - 1
        )
        notes = (_note("notes/t.md", "task", "Fresh task", "home", updated),)
        result = vault_source.review_from_notes(_review(), notes, today)
        assert len(result.stale_cases) == 0

    def test_no_updated_is_not_stale(self) -> None:
        """A task without an updated field is not stale."""
        today = _today()
        notes = (_note("notes/t.md", "task", "No update", "home", None),)
        result = vault_source.review_from_notes(_review(), notes, today)
        assert len(result.stale_cases) == 0


class TestOldProjectAndObligation:
    """Old projects and obligations are not stale cases."""

    def test_old_project_not_stale(self) -> None:
        """A project note is never a stale case."""
        today = _today()
        old_date = dt.datetime(2020, 1, 1, tzinfo=dt.UTC)
        notes = (_note("projects/p.md", "project", "Old project", "", old_date),)
        result = vault_source.review_from_notes(_review(), notes, today)
        assert len(result.stale_cases) == 0

    def test_old_obligation_not_stale(self) -> None:
        """An obligation note is never a stale case."""
        today = _today()
        old_date = dt.datetime(2020, 1, 1, tzinfo=dt.UTC)
        notes = (_note("obligations/o.md", "obligation", "Old obligation", "", old_date),)
        result = vault_source.review_from_notes(_review(), notes, today)
        assert len(result.stale_cases) == 0


class TestLeads:
    """Notes under notes/leads/ are leads; others are not."""

    def test_lead_with_updated(self) -> None:
        """A note under notes/leads/ is a lead with updated as ISO text."""
        today = _today()
        updated = dt.datetime(2026, 1, 5, tzinfo=dt.UTC)
        notes = (_note("notes/leads/lead1.md", "lead", "New lead", "sales", updated),)
        result = vault_source.review_from_notes(_review(), notes, today)
        assert len(result.leads) == 1
        assert result.leads[0].title == "New lead"
        assert result.leads[0].when == "2026-01-05"

    def test_lead_without_updated(self) -> None:
        """A lead without updated has when None and comes first."""
        today = _today()
        notes = (
            _note("notes/leads/lead1.md", "lead", "B lead", "sales", None),
            _note(
                "notes/leads/lead2.md",
                "lead",
                "A lead",
                "sales",
                dt.datetime(2026, 1, 5, tzinfo=dt.UTC),
            ),
        )
        result = vault_source.review_from_notes(_review(), notes, today)
        assert len(result.leads) == 2
        assert result.leads[0].when is None
        assert result.leads[0].title == "B lead"

    def test_note_not_in_leads_dir(self) -> None:
        """A note not under notes/leads/ is not a lead."""
        today = _today()
        notes = (_note("notes/t.md", "task", "Not a lead", "home", None),)
        result = vault_source.review_from_notes(_review(), notes, today)
        assert len(result.leads) == 0


class TestRenewalsRulesBudget:
    """Renewals, rules and the budget line do not change."""

    def test_renewals_unchanged(self) -> None:
        """Renewals in the review are not modified."""
        today = _today()
        review = WeeklyReview(
            date="2026-01-11", stale_cases=(), renewals=("old renewal",), leads=()
        )
        result = vault_source.review_from_notes(review, (), today)
        assert result.renewals == ("old renewal",)

    def test_rules_unchanged(self) -> None:
        """Rules to confirm in the review are not modified."""
        today = _today()
        review = WeeklyReview(
            date="2026-01-11", stale_cases=(), rules_to_confirm=("old rule",), leads=()
        )
        result = vault_source.review_from_notes(review, (), today)
        assert result.rules_to_confirm == ("old rule",)

    def test_budget_unchanged(self) -> None:
        """Budget line in the review is not modified."""
        today = _today()
        review = WeeklyReview(date="2026-01-11", stale_cases=(), budget="Custom budget", leads=())
        result = vault_source.review_from_notes(review, (), today)
        assert result.budget == "Custom budget"


class TestOldStaleCasesAndLeadsRemoved:
    """Old stale cases and leads from personal.db are gone from the result."""

    def test_old_stale_cases_removed(self) -> None:
        """Old stale cases in the review are replaced."""
        today = _today()
        review = WeeklyReview(
            date="2026-01-11",
            stale_cases=("old stale",),
            leads=(),
        )
        notes = (_note("notes/t.md", "task", "New stale", "home", None),)
        result = vault_source.review_from_notes(review, notes, today)
        assert result.stale_cases == ()
        assert len(result.stale_cases) == 0

    def test_old_leads_removed(self) -> None:
        """Old leads in the review are replaced."""
        today = _today()
        review = WeeklyReview(
            date="2026-01-11",
            stale_cases=(),
            leads=("old lead",),
        )
        notes = ()
        result = vault_source.review_from_notes(review, notes, today)
        assert result.leads == ()


class TestNotesEmpty:
    """When notes is empty, old stale cases and leads are gone."""

    def test_empty_notes_clears_stale_cases(self) -> None:
        """Empty notes means no stale cases."""
        today = _today()
        review = WeeklyReview(
            date="2026-01-11",
            stale_cases=("old stale",),
            leads=("old lead",),
        )
        result = vault_source.review_from_notes(review, (), today)
        assert result.stale_cases == ()
        assert result.leads == ()


class TestNotesNone:
    """When notes is None, stale_cases is VAULT_DOWN and leads is empty."""

    def test_notes_none(self) -> None:
        """notes None gives VAULT_DOWN as stale_cases and empty leads."""
        today = _today()
        review = WeeklyReview(
            date="2026-01-11",
            stale_cases=("old stale",),
            leads=("old lead",),
            renewals=("old renewal",),
            rules_to_confirm=("old rule",),
            budget="Custom budget",
        )
        result = vault_source.review_from_notes(review, None, today)
        assert result.stale_cases == (vault_source.VAULT_DOWN,)
        assert result.leads == ()
        assert result.renewals == ("old renewal",)
        assert result.rules_to_confirm == ("old rule",)
        assert result.budget == "Custom budget"
