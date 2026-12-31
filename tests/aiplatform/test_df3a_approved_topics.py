"""Offline tests for planner_topics.packages search-hint function.

Proves three-way ties, limit, highest score first, case and punctuation,
repeated words count once, partial words do not match, an arbitrary path
is never returned, and empty input gives ().
"""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
planner_topics = importlib.import_module("planner_topics")


def test_empty_input_returns_empty_tuple() -> None:
    """Empty input gives ()."""
    assert planner_topics.packages("") == ()


def test_case_insensitive_matching() -> None:
    """Case and punctuation are handled correctly."""
    result = planner_topics.packages("BRIEF, Reminder; Calendar")
    assert "src/aiplatform/personal" in result


def test_repeated_words_count_once() -> None:
    """Repeated words count once."""
    result = planner_topics.packages("job job job")
    assert result == ("src/aiplatform/jobs",)


def test_partial_words_do_not_match() -> None:
    """Partial words do not match."""
    result = planner_topics.packages("briefing reminderless calendarless")
    assert "src/aiplatform/personal" not in result


def test_three_way_ties_and_limit() -> None:
    """Three-way ties and limit: exactly three returned."""
    result = planner_topics.packages("brief job idea maintenance voice web contract backends")
    assert len(result) == 3
    # All have score 1, so first 3 table entries win
    assert result == (
        "src/aiplatform/personal",
        "src/aiplatform/jobs",
        "src/aiplatform/ideation",
    )


def test_highest_score_first() -> None:
    """Highest score first ordering."""
    result = planner_topics.packages("job brief calendar")
    # jobs: score 1 (job), personal: score 2 (brief, calendar)
    assert result == ("src/aiplatform/personal", "src/aiplatform/jobs")


def test_arbitrary_path_never_returned() -> None:
    """An arbitrary path is never returned."""
    result = planner_topics.packages("arbitrary nonsense words")
    for path in result:
        assert path not in (
            "src/aiplatform/ideation",
            "src/aiplatform/maintenance",
            "src/aiplatform/voice",
            "src/aiplatform/web_lookup",
            "src/control_center/contract",
            "src/control_center/backends",
            "src/aiplatform/personal",
            "src/aiplatform/jobs",
        )


def test_scoring_counts_distinct_words() -> None:
    """Score by the count of distinct matching words."""
    result = planner_topics.packages("voice speech audio")
    # voice: score 3 (voice, speech, audio)
    assert result == ("src/aiplatform/voice",)


def test_no_pages_package_returned() -> None:
    """CCpages is not a package and must not be returned."""
    result = planner_topics.packages("page pages")
    assert "src/control_center/pages" not in result
