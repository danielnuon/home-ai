"""Tests for src/aiplatform/jobs/triage_reply.py – verdict JSON reading."""

import pytest

from aiplatform.jobs.maintenance_triage import triage_messages
from aiplatform.jobs.triage_reply import (
    FORMAT,
    parse_verdict,
    proven_test,
    verdict_messages,
)
from aiplatform.maintenance.findings import Finding


def _make_finding(
    id: str = "F-000001",
    category: str = "bug",
    location: str = "a.py:10",
    evidence: tuple[str, ...] = (),
) -> Finding:
    """Create a minimal Finding for testing."""
    return Finding(
        id=id,
        repo="demo",
        fingerprint="fp",
        title="Test finding",
        detail="Some detail",
        location=location,
        category=category,
        severity=3,
        confidence=5,
        blast_radius=2,
        effort=1,
        evidence=evidence,
        status="open",
        link=None,
        reason=None,
        first_seen="2026-01-01T00:00:00+00:00",
        last_seen="2026-01-01T00:00:00+00:00",
        updated="2026-01-01T00:00:00+00:00",
    )


# ── Three recommendations that parse bare and inside a fence ──────────


_RECS = [
    "Add the missing } in x",
    "Remove the { there",
    "Use ```x``` here",
]


@pytest.mark.parametrize("rec", _RECS)
def test_recommendation_bare(rec: str) -> None:
    """Three recommendations parse when bare."""
    reply = '{"real": true, "failing_test": "", "recommendation": "' + rec + '"}'
    v = parse_verdict(reply)
    assert v.recommendation == rec


@pytest.mark.parametrize("rec", _RECS)
def test_recommendation_in_fence(rec: str) -> None:
    """Three recommendations parse when inside a ```json fence."""
    reply = '```json\n{"real": true, "failing_test": "", "recommendation": "' + rec + '"}\n```'
    v = parse_verdict(reply)
    assert v.recommendation == rec


# ── _extract_json ValueError cases ────────────────────────────────────


def test_two_objects() -> None:
    """Two JSON objects raise ValueError via parse_verdict."""
    reply = '{"real": true, "failing_test": "", "recommendation": "a"} {"b": 2}'
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_two_fences() -> None:
    """Two fences one after the other raise ValueError via parse_verdict."""
    reply = (
        '```json\n{"real": true, "failing_test": "", "recommendation": "a"}\n```\n```json\n{}\n```'
    )
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_text_before_object() -> None:
    """Text before the object raises ValueError via parse_verdict."""
    reply = 'hello\n```json\n{"real": true, "failing_test": "", "recommendation": "ok"}\n```'
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_array() -> None:
    """An array raises ValueError (not an object) via parse_verdict."""
    reply = "[1, 2, 3]"
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_unclosed_fence() -> None:
    """A fence that is never closed raises ValueError via parse_verdict."""
    reply = '```json\n{"real": true, "failing_test": "", "recommendation": "ok"}'
    with pytest.raises(ValueError):
        parse_verdict(reply)


# ── _check_recommendation control characters ──────────────────────────


def _make_verdict_json(recommendation: str) -> str:
    """Build a minimal verdict JSON string with the given recommendation."""
    return f'{{"real": true, "failing_test": "", "recommendation": "{recommendation}"}}'


@pytest.mark.parametrize("ch", ["\t", "\x7f", "\x85", "\u2028", "\u202e"])
def test_recommendation_control_char(ch: str) -> None:
    """Recommendations with control chars in the middle raise ValueError."""
    reply = _make_verdict_json("hello" + ch + "world")
    with pytest.raises(ValueError):
        parse_verdict(reply)


# ── Length limits ─────────────────────────────────────────────────────


def test_reply_10000_parses() -> None:
    """A reply of exactly 10,000 characters parses."""
    good = '{"real": true, "failing_test": "", "recommendation": "ok"}'
    padded = good + " " * (10_000 - len(good))
    v = parse_verdict(padded)
    assert v.real is True


def test_reply_10001_refused() -> None:
    """A reply of 10,001 characters is refused."""
    good = '{"real": true, "failing_test": "", "recommendation": "ok"}'
    padded = good + " " * (10_001 - len(good))
    with pytest.raises(ValueError):
        parse_verdict(padded)


def test_failing_test_300_parses() -> None:
    """A failing_test of exactly 300 characters parses."""
    ft = "x" * 300
    reply = f'{{"real": true, "failing_test": "{ft}", "recommendation": "ok"}}'
    v = parse_verdict(reply)
    assert v.failing_test == ft


def test_recommendation_1000_parses() -> None:
    """A recommendation of exactly 1,000 characters parses."""
    rec = "x" * 1_000
    reply = f'{{"real": true, "failing_test": "", "recommendation": "{rec}"}}'
    v = parse_verdict(reply)
    assert v.recommendation == rec


# ── verdict_messages ──────────────────────────────────────────────────


def test_verdict_messages_system_message() -> None:
    r"""The system message is triage_messages(finding) followed by \n\n and FORMAT."""
    finding = _make_finding()
    messages = verdict_messages(finding)
    expected = triage_messages(finding)[0]["content"] + "\n\n" + FORMAT
    assert messages[0]["content"] == expected


# ── proven_test ───────────────────────────────────────────────────────


def test_proven_test_style_category() -> None:
    """proven_test gives exactly '' when category is style."""
    finding = _make_finding(category="style", evidence=("a.py:10::test_foo",))
    v = parse_verdict('{"real": true, "failing_test": "a.py:10::test_foo", "recommendation": "ok"}')
    assert proven_test(finding, v) == ""


def test_proven_test_empty_failing_test() -> None:
    """proven_test gives exactly '' when failing_test is empty."""
    finding = _make_finding(evidence=("a.py:10::test_foo",))
    v = parse_verdict('{"real": true, "failing_test": "", "recommendation": "ok"}')
    assert proven_test(finding, v) == ""


def test_proven_test_wrong_location() -> None:
    """proven_test gives exactly '' when location is of another file."""
    finding = _make_finding(
        location="other.py:20",
        evidence=("a.py:10::test_foo",),
    )
    v = parse_verdict('{"real": true, "failing_test": "a.py:10::test_foo", "recommendation": "ok"}')
    assert proven_test(finding, v) == ""
