"""Tests for selected_passages, labels, and guide_messages integration."""

import json
from collections.abc import Generator

import pytest

from aiplatform.jobs.guide_ask import GUIDE_PROMPT, guide_messages, labels
from aiplatform.jobs.guide_context import guide_context, selected_passages


def test_exact_fit_first_passage() -> None:
    """First passage fits exactly at budget."""
    hits = [{"title": "A", "content": "x"}]
    # [A]\nx = 5 chars
    result = selected_passages(hits, 5)
    assert len(result) == 1
    hit, passage = result[0]
    assert passage == "[A]\nx"
    assert hit["title"] == "A"
    assert hit["content"] == "x"


def test_one_char_overflow_first_passage() -> None:
    """First passage exceeds budget by one character returns empty."""
    hits = [{"title": "A", "content": "x"}]
    # [A]\nx = 5 chars, budget 4 is too short
    result = selected_passages(hits, 4)
    assert result == []


def test_exact_fit_second_passage() -> None:
    """Second passage fits exactly including separator newlines."""
    hits = [
        {"title": "A", "content": "x"},
        {"title": "B", "content": "y"},
    ]
    # [A]\nx\n\n[B]\ny = 5 + 2 + 5 = 12 chars
    result = selected_passages(hits, 12)
    assert len(result) == 2
    _, p0 = result[0]
    _, p1 = result[1]
    assert p0 == "[A]\nx"
    assert p1 == "[B]\ny"


def test_one_char_overflow_second_passage() -> None:
    """Second passage would exceed budget by one character stops after first."""
    hits = [
        {"title": "A", "content": "x"},
        {"title": "B", "content": "y"},
    ]
    # [A]\nx = 5, [A]\nx\n\n[B]\ny = 12, budget 11 stops after first
    result = selected_passages(hits, 11)
    assert len(result) == 1
    _, p0 = result[0]
    assert p0 == "[A]\nx"


def test_identical_title_content_different_labels() -> None:
    """Dedup identical (title, content) but different labels keeps first."""
    hits = [
        {"title": "A", "content": "hello", "path": "/first"},
        {"title": "A", "content": "hello", "path": "/second"},
        {"title": "B", "content": "world", "path": "/third"},
    ]
    result = selected_passages(hits, 100)
    assert len(result) == 2
    assert result[0][0]["path"] == "/first"
    assert result[1][0]["path"] == "/third"


def test_tiny_hit_after_too_large_middle() -> None:
    """Later tiny hit after too-large middle item is skipped."""
    hits = [
        {"title": "A", "content": "hello"},
        {"title": "B", "content": "very very very very long content"},
        {"title": "C", "content": "x"},
    ]
    # [A]\nhello = 11, middle is 41 chars, [C]\nx = 5
    # budget 15 fits A but not A + separator + B
    result = selected_passages(hits, 15)
    assert len(result) == 1
    _, p0 = result[0]
    assert p0 == "[A]\nhello"


def test_repeated_path() -> None:
    """Repeated path appears only once in labels."""
    hits = [
        {"title": "A", "content": "hello", "path": "/docs"},
        {"title": "B", "content": "world", "path": "/docs"},
        {"title": "C", "content": "foo", "path": "/other"},
    ]
    result = labels(hits)
    assert result == ("/docs", "/other")


def test_one_shot_iterable() -> None:
    """One-shot iterable works on guide_context."""

    def gen_hits() -> "Generator[dict[str, str], None, None]":
        yield {"title": "A", "content": "hello"}
        yield {"title": "B", "content": "world"}

    result = guide_context(gen_hits(), 100)
    assert result == "[A]\nhello\n\n[B]\nworld"


def test_hostile_string_in_path_question_context_passage() -> None:
    """Hostile string in path starting with slash, question, context, and passage at once."""
    hostile_path = "/slash?question&context#passage"
    hits = [
        {"title": "A", "content": "hello", "path": hostile_path},
    ]
    result = guide_context(hits, 100)
    assert result == "[A]\nhello"
    # Path should not appear in the output
    assert hostile_path not in result


def test_system_message_is_guide_prompt() -> None:
    """System message is exactly GUIDE_PROMPT."""
    msgs = guide_messages("test", "/page", None, [])
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == GUIDE_PROMPT


def test_user_role_is_user() -> None:
    """User role is 'user'."""
    msgs = guide_messages("test", "/page", None, [])
    assert msgs[1]["role"] == "user"


def test_payload_contains_four_values_only() -> None:
    """Payload contains the four original data values only."""
    msgs = guide_messages(
        "what is it?",
        "/docs/guide",
        "some context here",
        [{"title": "A", "content": "hello", "path": "/docs/guide"}],
    )
    payload = json.loads(msgs[1]["content"])
    assert set(payload.keys()) == {"context", "page", "passages", "question"}
    assert payload["question"] == "what is it?"
    assert payload["page"] == "/docs/guide"
    assert payload["context"] == "some context here"
    assert payload["passages"] == "[A]\nhello"


def test_labels_compares_against_literal() -> None:
    """Labels match literal expectations for selected hits."""
    hits = [
        {"title": "A", "content": "hello", "path": "/alpha"},
        {"title": "B", "content": "world", "path": "/beta"},
        {"title": "A", "content": "hello", "path": "/gamma"},
        {"title": "C", "content": "foo", "path": "/delta"},
    ]
    expected_labels = ("/alpha", "/beta", "/delta")
    assert labels(hits) == expected_labels


def test_passages_compares_against_literal() -> None:
    """Parsed JSON passages match literal expectations."""
    msgs = guide_messages(
        "query",
        "/page",
        "ctx",
        [
            {"title": "X", "content": "one", "path": "/a"},
            {"title": "Y", "content": "two", "path": "/b"},
        ],
    )
    payload = json.loads(msgs[1]["content"])
    assert payload["passages"] == "[X]\none\n\n[Y]\ntwo"


def test_negative_budget_raises() -> None:
    """Negative budget raises ValueError."""
    with pytest.raises(ValueError, match="budget must not be negative"):
        selected_passages([], -1)


def test_empty_hits_returns_empty() -> None:
    """Empty hits returns empty list."""
    result = selected_passages([], 100)
    assert result == []


def test_guide_context_empty_returns_empty_string() -> None:
    """guide_context with empty hits returns empty string."""
    assert guide_context([], 100) == ""
