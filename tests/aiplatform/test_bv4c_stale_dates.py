"""Sort old tasks by date before their title even when titles conflict."""

import datetime as dt

from aiplatform.personal import vault_source
from aiplatform.personal.weekly import STALE_DAYS
from tests.aiplatform.test_bv4_weekly_from_notes import _note, _review, _today


def test_sort_stale_tasks_by_date_then_title() -> None:
    """Three tasks with deliberate input order verify date-then-title sort."""
    today = _today()
    # All dates at least STALE_DAYS + 10 ago
    oldest_date = today - dt.timedelta(days=STALE_DAYS + 10)
    newer_date = today - dt.timedelta(days=STALE_DAYS + 5)

    oldest_updated = dt.datetime(
        oldest_date.year, oldest_date.month, oldest_date.day, tzinfo=dt.UTC
    )
    newer_updated = dt.datetime(newer_date.year, newer_date.month, newer_date.day, tzinfo=dt.UTC)

    # Deliberate input order: Banana, Apple, Zulu
    notes = (
        _note("notes/banana.md", "task", "Banana", "home", newer_updated),
        _note("notes/apple.md", "task", "Apple", "home", newer_updated),
        _note("notes/zulu.md", "task", "Zulu", "home", oldest_updated),
    )

    review = _review()
    result = vault_source.review_from_notes(review, notes, today)

    # Expected chronological order: Zulu (oldest), Apple (newer, alphabetically first), Banana (newer, alphabetically second)
    assert len(result.stale_cases) == 3
    assert result.stale_cases[0].title == "Zulu"
    assert result.stale_cases[0].when == oldest_date.isoformat()
    assert result.stale_cases[1].title == "Apple"
    assert result.stale_cases[1].when == newer_date.isoformat()
    assert result.stale_cases[2].title == "Banana"
    assert result.stale_cases[2].when == newer_date.isoformat()
