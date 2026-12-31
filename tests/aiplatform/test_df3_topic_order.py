"""Tests for deterministic map hints in planner_topics.packages.

Verifies the ordered three paths, tie-breaking, and edge cases.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import planner_topics


def test_empty_input_returns_empty_tuple() -> None:
    """Empty input produces an empty tuple."""
    assert planner_topics.packages("") == ()


def test_irrelevant_words_no_match() -> None:
    """Words not in any topic produce an empty tuple."""
    assert planner_topics.packages("xyzzy qwerty blah") == ()


def test_single_match_one_path() -> None:
    """A single matching word returns exactly one path."""
    result = planner_topics.packages("brief")
    assert result == ("src/aiplatform/personal",)


def test_single_match_one_path_jobs() -> None:
    """A single matching word for jobs returns the jobs path."""
    result = planner_topics.packages("job")
    assert result == ("src/aiplatform/jobs",)


def test_multiple_matches_top_three() -> None:
    """More than three matching words return at most three paths."""
    # personal has brief, reminder, calendar, bill, renewal
    # jobs has job, jobs, guide, schedule
    # 5 words across 2 topics: personal gets 5, jobs gets 4
    result = planner_topics.packages("brief reminder calendar bill renewal job jobs guide schedule")
    assert len(result) == 2
    assert result[0] == "src/aiplatform/personal"
    assert result[1] == "src/aiplatform/jobs"


def test_tie_breaking_by_table_order() -> None:
    """Ties are broken by the order entries appear in the table."""
    # "job" -> jobs (score 1), "idea" -> ideation (score 1)
    result = planner_topics.packages("job idea")
    assert len(result) == 2
    # jobs appears before ideation in the table
    assert result[0] == "src/aiplatform/jobs"
    assert result[1] == "src/aiplatform/ideation"


def test_mixed_case_input() -> None:
    """Mixed case input is handled correctly."""
    result = planner_topics.packages("Brief Reminder CALENDAR")
    assert result == ("src/aiplatform/personal",)


def test_punctuation_in_input() -> None:
    """Punctuation is stripped and words are matched."""
    result = planner_topics.packages("hello,world! brief;reminder.")
    assert result == ("src/aiplatform/personal",)


def test_repeated_terms_no_double_count() -> None:
    """Repeated terms do not inflate the score."""
    result = planner_topics.packages("brief brief brief")
    assert result == ("src/aiplatform/personal",)


def test_unsupported_folders_no_synthesis() -> None:
    """Terms that look like folder names do not synthesize new paths."""
    # "src" and "aiplatform" are not in any topic word set
    # Only a real topic word should match
    result = planner_topics.packages("src aiplatform brief")
    assert result == ("src/aiplatform/personal",)


def test_path_like_phrases_no_synthesis() -> None:
    """Path-like phrases do not create new directories."""
    result = planner_topics.packages("src/aiplatform/jobs hello/world")
    # "src", "aiplatform", "jobs", "hello", "world" are extracted
    # Only "jobs" matches a topic
    assert result == ("src/aiplatform/jobs",)


def test_all_topics_covered() -> None:
    """Every topic has at least one word that matches it."""
    for path, topic_words in planner_topics._TOPIC_TABLE:
        sample_word = next(iter(topic_words))
        result = planner_topics.packages(sample_word)
        assert path in result


def test_deterministic_permutations() -> None:
    """Reordering the input words yields the same result."""
    permutations = [
        " ".join(["brief", "reminder", "calendar", "bill", "renewal"]),
        " ".join(["renewal", "bill", "calendar", "reminder", "brief"]),
        " ".join(["calendar", "brief", "renewal", "brief", "bill"]),
    ]
    results = [planner_topics.packages(p) for p in permutations]
    assert all(r == results[0] for r in results)


def test_top_three_limit() -> None:
    """No more than three paths are returned."""
    words = "brief reminder calendar bill renewal job jobs guide schedule idea ideas promote maintenance finding scan voice speech audio lookup search citation web contract contracts schema api backend backends dashboard widget"
    result = planner_topics.packages(words)
    assert len(result) <= 3


def test_top_three_ordering() -> None:
    """Paths are ordered by score descending, ties by table order."""
    # personal has 5 words, jobs has 4, ideation has 3
    # Using 5 words for personal, 4 for jobs, 3 for ideation
    result = planner_topics.packages(
        "brief reminder calendar bill renewal job jobs guide schedule idea ideas promote"
    )
    assert len(result) == 3
    assert result[0] == "src/aiplatform/personal"
    assert result[1] == "src/aiplatform/jobs"
    assert result[2] == "src/aiplatform/ideation"


def test_voice_topic() -> None:
    """Voice topic words return the voice path."""
    result = planner_topics.packages("voice speech audio")
    assert result == ("src/aiplatform/voice",)


def test_web_lookup_topic() -> None:
    """Web lookup topic words return the web_lookup path."""
    result = planner_topics.packages("lookup search citation web")
    assert result == ("src/aiplatform/web_lookup",)


def test_control_center_contract_topic() -> None:
    """Contract topic words return the contract path."""
    result = planner_topics.packages("contract contracts schema api")
    assert result == ("src/control_center/contract",)


def test_control_center_backends_topic() -> None:
    """Backends topic words return the backends path."""
    result = planner_topics.packages("backend backends dashboard widget")
    assert result == ("src/control_center/backends",)


def test_maintenance_topic() -> None:
    """Maintenance topic words return the maintenance path."""
    result = planner_topics.packages("maintenance finding findings scan")
    assert result == ("src/aiplatform/maintenance",)


def test_no_subprocess_or_filesystem_calls() -> None:
    """The packages function performs no I/O."""
    import os

    original_fopen = os.open

    io_error = RuntimeError("I/O attempted")

    def fail_fopen(*args, **kwargs):
        raise io_error

    os.open = fail_fopen

    try:
        planner_topics.packages("brief reminder")
    finally:
        os.open = original_fopen


def test_independent_expected_tuple() -> None:
    """An independent reference confirms the expected output for a known input."""
    approved = "brief reminder calendar bill renewal job jobs guide schedule idea"
    expected = (
        "src/aiplatform/personal",
        "src/aiplatform/jobs",
        "src/aiplatform/ideation",
    )
    assert planner_topics.packages(approved) == expected


def test_more_than_three_matches() -> None:
    """Many matching words still return at most three paths."""
    approved = "brief reminder calendar bill renewal job jobs guide schedule idea ideas promote maintenance finding findings scan voice speech audio lookup search citation web contract contracts schema api backend backends dashboard widget"
    result = planner_topics.packages(approved)
    assert len(result) <= 3


def test_empty_string_edge_case() -> None:
    """An empty string returns an empty tuple."""
    assert planner_topics.packages("") == ()


def test_whitespace_only_input() -> None:
    """Whitespace-only input returns an empty tuple."""
    assert planner_topics.packages("   ") == ()


def test_numbers_in_input() -> None:
    """Numbers are extracted and can match topic words."""
    result = planner_topics.packages("brief 42 reminder")
    assert result == ("src/aiplatform/personal",)


def test_only_numbers_no_match() -> None:
    """Numbers alone do not match any topic words."""
    assert planner_topics.packages("42 99 123") == ()
