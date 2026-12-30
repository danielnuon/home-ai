"""Tests for src/aiplatform/jobs/triage_reply.py – duplicate key rejection."""

import pytest

from aiplatform.jobs.triage_reply import parse_verdict

# ── Duplicate keys in raw JSON strings ────────────────────────────────


def test_duplicate_real_conflicting() -> None:
    """Duplicate real key with conflicting bools raises ValueError."""
    reply = '{"real": true, "real": false, "failing_test": "", "recommendation": "fix"}'
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_duplicate_real_identical() -> None:
    """Duplicate real key with identical bools raises ValueError."""
    reply = '{"real": true, "real": true, "failing_test": "", "recommendation": "fix"}'
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_duplicate_failing_test() -> None:
    """Duplicate failing_test key raises ValueError."""
    reply = '{"real": true, "failing_test": "a", "failing_test": "b", "recommendation": "fix"}'
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_duplicate_recommendation() -> None:
    """Duplicate recommendation key raises ValueError."""
    reply = '{"real": true, "failing_test": "", "recommendation": "a", "recommendation": "b"}'
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_duplicate_fenced() -> None:
    """Duplicate key inside a fenced block raises ValueError."""
    reply = (
        '```json\n{"real": true, "real": false, "failing_test": "", "recommendation": "fix"}\n```'
    )
    with pytest.raises(ValueError):
        parse_verdict(reply)


# ── Positive cases: escaped quotes, nested braces, literal backticks ──


def test_escaped_quotes() -> None:
    """Recommendation with escaped quotes parses correctly."""
    reply = '{"real": true, "failing_test": "", "recommendation": "Use \\"quotes\\" here"}'
    v = parse_verdict(reply)
    assert v.recommendation == 'Use "quotes" here'


def test_nested_braces() -> None:
    """Recommendation with nested braces parses correctly."""
    reply = '{"real": true, "failing_test": "", "recommendation": "Use {braces} here"}'
    v = parse_verdict(reply)
    assert v.recommendation == "Use {braces} here"


def test_literal_three_backticks() -> None:
    """Recommendation containing literal three backticks parses correctly."""
    reply = '{"real": true, "failing_test": "", "recommendation": "Use ```x``` here"}'
    v = parse_verdict(reply)
    assert v.recommendation == "Use ```x``` here"


# ── Length boundary: exactly 10 000 and 10 001 ───────────────────────


def test_exactly_10000_chars_valid() -> None:
    """A 10 000-character reply parses successfully."""
    valid_obj = '{"real": true, "failing_test": "", "recommendation": "fix"}'
    pad = " " * (10_000 - len(valid_obj))
    reply = valid_obj + pad
    assert len(reply) == 10_000
    v = parse_verdict(reply)
    assert v.real is True


def test_10001_chars_refused() -> None:
    """A 10 001-character reply raises ValueError."""
    valid_obj = '{"real": true, "failing_test": "", "recommendation": "fix"}'
    pad = " " * (10_001 - len(valid_obj))
    reply = valid_obj + pad
    assert len(reply) == 10_001
    with pytest.raises(ValueError):
        parse_verdict(reply)


# ── Two objects refused ──────────────────────────────────────────────


def test_two_objects_refused() -> None:
    """Two JSON objects in one reply raise ValueError."""
    reply = (
        '{"real": true, "failing_test": "", "recommendation": "a"} '
        '{"real": false, "failing_test": "", "recommendation": "b"}'
    )
    with pytest.raises(ValueError):
        parse_verdict(reply)
