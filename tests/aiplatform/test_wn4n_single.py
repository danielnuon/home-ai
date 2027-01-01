"""Weekly numbers: single attempt percentage and unreadable edge cases (wn4n)."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import weekly_numbers  # noqa: E402

END = datetime(2026, 1, 12, tzinfo=UTC)
DAY = timedelta(days=1)


def _make_figures(totals: dict[str, int], totals_before: dict[str, int]) -> dict[str, Any]:
    """Build a minimal figures dict with the given totals."""
    return {
        "version": 1,
        "end": END.isoformat(),
        "totals": totals,
        "totals_before": totals_before,
        "wall": None,
        "occupancy": None,
        "personas": [],
        "heals": {},
    }


def test_single_built_yields_100_percent() -> None:
    """Current week with one built attempt shows Share built: 100% (before: -)."""
    totals = {"attempts": 1, "review": 1, "failed": 0, "infra": 0, "skipped": 0, "wall_s": 0.0}
    totals_before = {
        "attempts": 0,
        "review": 0,
        "failed": 0,
        "infra": 0,
        "skipped": 0,
        "wall_s": 0.0,
    }
    figures = _make_figures(totals, totals_before)
    page_text = weekly_numbers.page(figures)
    assert "Share built: 100% (before: -)" in page_text


def test_zero_built_one_failed_yields_0_percent() -> None:
    """Current week with zero built and one failed shows Share built: 0% (before: 100%)."""
    totals = {"attempts": 1, "review": 0, "failed": 1, "infra": 0, "skipped": 0, "wall_s": 0.0}
    totals_before = {
        "attempts": 1,
        "review": 1,
        "failed": 0,
        "infra": 0,
        "skipped": 0,
        "wall_s": 0.0,
    }
    figures = _make_figures(totals, totals_before)
    page_text = weekly_numbers.page(figures)
    assert "Share built: 0% (before: 100%)" in page_text


def test_reviewer_rate_section_with_one_unreadable() -> None:
    """caught 1 tried 1 enough False unreadable 1: assert 1 of 1 (100%), too few, unreadable."""
    import reviewer_rate  # noqa: E402

    found = {"caught": 1, "tried": 1, "enough": False, "unreadable": 1}
    section_text = reviewer_rate.section(found)
    assert "- Known bugs caught: 1 of 1 (100%)" in section_text
    assert "- Too few to judge yet" in section_text
    assert "- Unreadable results: 1" in section_text


def test_reviewer_rate_section_no_unreadable_when_missing() -> None:
    """Omit unreadable line when the unreadable key is missing."""
    import reviewer_rate  # noqa: E402

    found = {"caught": 1, "tried": 1, "enough": True}
    section_text = reviewer_rate.section(found)
    assert "Unreadable results" not in section_text


def test_reviewer_rate_section_no_unreadable_when_zero() -> None:
    """Omit unreadable line when the unreadable key is zero."""
    import reviewer_rate  # noqa: E402

    found = {"caught": 1, "tried": 1, "enough": True, "unreadable": 0}
    section_text = reviewer_rate.section(found)
    assert "Unreadable results" not in section_text
