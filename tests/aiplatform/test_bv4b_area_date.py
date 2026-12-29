"""Area handling and date-based ordering for review_from_notes (bv4b)."""

import datetime as dt

from aiplatform.personal import vault_source
from aiplatform.personal.weekly import STALE_DAYS, WeeklyReview
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import Note


def _today() -> dt.date:
    """A fixed reference date."""
    return dt.date(2026, 1, 11)


def _note(
    rel: str,
    note_type: str,
    title: str,
    area: str | None = None,
    updated: dt.datetime | None = None,
) -> Note:
    """Build a synthetic Note."""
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


class TestStaleCasesAreaAndDate:
    """Two old tasks: one missing area, one with area; order by date then title."""

    def test_stale_cases_missing_and_nonempty_area(self) -> None:
        """Two stale tasks with different areas produce correct Items."""
        today = _today()
        stale_cutoff = dt.datetime(
            today.year, today.month, today.day, tzinfo=dt.UTC
        ) - dt.timedelta(days=STALE_DAYS)

        notes = (
            _note("notes/t1.md", "task", "Zeta task", "finance", stale_cutoff),
            _note("notes/t2.md", "task", "Alpha task", None, stale_cutoff - dt.timedelta(days=5)),
            _note(
                "notes/t3.md",
                "task",
                "Fresh task",
                "home",
                dt.datetime(today.year, today.month, today.day, tzinfo=dt.UTC),
            ),
        )
        result = vault_source.review_from_notes(_review(), notes, today)

        stale = result.stale_cases
        assert len(stale) == 2

        # Alpha task is older (5 days before cutoff) so it comes first
        assert stale[0].title == "Alpha task"
        assert stale[0].when == (stale_cutoff - dt.timedelta(days=5)).date().isoformat()
        assert stale[0].ref == "notes/t2.md"
        assert stale[0].domain == ""

        assert stale[1].title == "Zeta task"
        assert stale[1].when == stale_cutoff.date().isoformat()
        assert stale[1].ref == "notes/t1.md"
        assert stale[1].domain == "finance"


class TestLeadsAreaAndDate:
    """Four leads: missing area, nonempty area, undated first, date then title."""

    def test_leads_order_with_area_and_date(self) -> None:
        """Four leads sorted: undated first, then by date, then by title."""
        today = _today()

        notes = (
            _note("notes/leads/z.md", "lead", "Zebra lead", None, None),
            _note(
                "notes/leads/a.md",
                "lead",
                "Apple lead",
                "sales",
                dt.datetime(2026, 1, 5, tzinfo=dt.UTC),
            ),
            _note(
                "notes/leads/b.md",
                "lead",
                "Banana lead",
                "sales",
                dt.datetime(2026, 1, 5, tzinfo=dt.UTC),
            ),
            _note(
                "notes/leads/c.md",
                "lead",
                "Cherry lead",
                "finance",
                dt.datetime(2026, 1, 8, tzinfo=dt.UTC),
            ),
        )
        result = vault_source.review_from_notes(_review(), notes, today)

        leads = result.leads
        assert len(leads) == 4

        # Undated lead comes first
        assert leads[0].title == "Zebra lead"
        assert leads[0].when is None
        assert leads[0].ref == "notes/leads/z.md"
        assert leads[0].domain == ""

        # Same-day tie broken by title: Apple < Banana
        assert leads[1].title == "Apple lead"
        assert leads[1].when == "2026-01-05"
        assert leads[1].ref == "notes/leads/a.md"
        assert leads[1].domain == "sales"

        assert leads[2].title == "Banana lead"
        assert leads[2].when == "2026-01-05"
        assert leads[2].ref == "notes/leads/b.md"
        assert leads[2].domain == "sales"

        # Different date comes later
        assert leads[3].title == "Cherry lead"
        assert leads[3].when == "2026-01-08"
        assert leads[3].ref == "notes/leads/c.md"
        assert leads[3].domain == "finance"

    def test_leads_input_order_differs_from_output(self) -> None:
        """Input order is shuffled but output is sorted correctly."""
        today = _today()

        notes = (
            _note(
                "notes/leads/c.md",
                "lead",
                "Cherry lead",
                "finance",
                dt.datetime(2026, 1, 8, tzinfo=dt.UTC),
            ),
            _note("notes/leads/z.md", "lead", "Zebra lead", None, None),
            _note(
                "notes/leads/b.md",
                "lead",
                "Banana lead",
                "sales",
                dt.datetime(2026, 1, 5, tzinfo=dt.UTC),
            ),
            _note(
                "notes/leads/a.md",
                "lead",
                "Apple lead",
                "sales",
                dt.datetime(2026, 1, 5, tzinfo=dt.UTC),
            ),
        )
        result = vault_source.review_from_notes(_review(), notes, today)

        leads = result.leads
        assert len(leads) == 4
        assert leads[0].title == "Zebra lead"
        assert leads[0].when is None
        assert leads[1].title == "Apple lead"
        assert leads[1].when == "2026-01-05"
        assert leads[2].title == "Banana lead"
        assert leads[2].when == "2026-01-05"
        assert leads[3].title == "Cherry lead"
        assert leads[3].when == "2026-01-08"

    def test_leads_preserves_area_exactly(self) -> None:
        """Non-empty area strings are preserved exactly; missing area becomes empty string."""
        today = _today()

        notes = (
            _note(
                "notes/leads/x.md",
                "lead",
                "X lead",
                "my-area",
                dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
            ),
            _note(
                "notes/leads/y.md", "lead", "Y lead", None, dt.datetime(2026, 1, 2, tzinfo=dt.UTC)
            ),
        )
        result = vault_source.review_from_notes(_review(), notes, today)

        leads = result.leads
        assert len(leads) == 2
        assert leads[0].title == "X lead"
        assert leads[0].domain == "my-area"
        assert leads[1].title == "Y lead"
        assert leads[1].domain == ""

    def test_combined_missing_and_nonempty_areas_in_leads(self) -> None:
        """Four leads with mix of missing and nonempty areas, undated plus dated."""
        today = _today()

        notes = (
            _note(
                "notes/leads/4.md", "lead", "D lead", "ops", dt.datetime(2026, 1, 3, tzinfo=dt.UTC)
            ),
            _note("notes/leads/1.md", "lead", "A lead", None, None),
            _note(
                "notes/leads/2.md", "lead", "B lead", "hr", dt.datetime(2026, 1, 3, tzinfo=dt.UTC)
            ),
            _note(
                "notes/leads/3.md", "lead", "C lead", None, dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
            ),
        )
        result = vault_source.review_from_notes(_review(), notes, today)

        leads = result.leads
        assert len(leads) == 4

        # Undated first
        assert leads[0].title == "A lead"
        assert leads[0].when is None
        assert leads[0].domain == ""

        # Then by date, then title: 2026-01-01 < 2026-01-03
        assert leads[1].title == "C lead"
        assert leads[1].when == "2026-01-01"
        assert leads[1].domain == ""

        # Same date tie: B < D
        assert leads[2].title == "B lead"
        assert leads[2].when == "2026-01-03"
        assert leads[2].domain == "hr"

        assert leads[3].title == "D lead"
        assert leads[3].when == "2026-01-03"
        assert leads[3].domain == "ops"
