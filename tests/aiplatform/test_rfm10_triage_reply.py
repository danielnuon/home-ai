"""Tests for src/aiplatform/jobs/triage_reply.py."""

import json

import hypothesis
import pytest

from aiplatform.jobs.triage_reply import (
    FORMAT,
    Verdict,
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


# ── verdict_messages ──────────────────────────────────────────────


def test_verdict_messages_includes_format_once() -> None:
    """The system message holds FORMAT exactly once."""
    finding = _make_finding()
    msgs = verdict_messages(finding)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "system"
    assert FORMAT in msgs[0]["content"]
    assert msgs[0]["content"].count(FORMAT) == 1


def test_verdict_messages_user_json_unchanged() -> None:
    """The user message is the unchanged JSON dump of the finding."""
    finding = _make_finding()
    msgs = verdict_messages(finding)
    user_data = {
        "id": finding.id,
        "category": finding.category,
        "title": finding.title,
        "detail": finding.detail,
        "location": finding.location,
        "evidence": finding.evidence,
    }
    assert msgs[1]["role"] == "user"
    assert msgs[1]["content"] == json.dumps(user_data, ensure_ascii=False)


# ── parse_verdict ─────────────────────────────────────────────────


def _valid_json(real: bool = True, failing_test: str = "", recommendation: str = "fix it") -> str:
    """Return a valid JSON verdict string."""
    return json.dumps(
        {"real": real, "failing_test": failing_test, "recommendation": recommendation}
    )


def test_bare_object_parses() -> None:
    """A bare JSON object parses."""
    result = parse_verdict(_valid_json())
    assert result.real is True
    assert result.failing_test == ""
    assert result.recommendation == "fix it"


def test_fenced_object_parses() -> None:
    """A JSON object inside a Markdown code fence parses."""
    reply = f"```json\n{_valid_json()}\n```"
    result = parse_verdict(reply)
    assert result.real is True


def test_fenced_object_without_json_lang_parses() -> None:
    """A JSON object inside a plain code fence parses."""
    reply = f"```\n{_valid_json()}\n```"
    result = parse_verdict(reply)
    assert result.real is True


def test_two_objects_raises() -> None:
    """Two JSON objects in the reply raises ValueError."""
    reply = _valid_json() + " " + _valid_json()
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_real_is_int_raises() -> None:
    """A non-bool real value raises ValueError."""
    reply = json.dumps({"real": 1, "failing_test": "", "recommendation": "fix it"})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_real_is_string_raises() -> None:
    """A string real value raises ValueError."""
    reply = json.dumps({"real": "yes", "failing_test": "", "recommendation": "fix it"})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_missing_key_raises() -> None:
    """A missing key raises ValueError."""
    reply = json.dumps({"real": True, "failing_test": ""})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_extra_key_raises() -> None:
    """An extra key raises ValueError."""
    reply = json.dumps({"real": True, "failing_test": "", "recommendation": "fix it", "extra": 1})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_reply_too_long_raises() -> None:
    """A reply over 10,000 characters raises ValueError."""
    reply = "x" * 10_001
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_recommendation_blank_raises() -> None:
    """A blank recommendation raises ValueError."""
    reply = json.dumps({"real": True, "failing_test": "", "recommendation": ""})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_recommendation_too_long_raises() -> None:
    """A recommendation over 1,000 characters raises ValueError."""
    reply = json.dumps({"real": True, "failing_test": "", "recommendation": "x" * 1_001})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_failing_test_too_long_raises() -> None:
    """A failing_test over 300 characters raises ValueError."""
    reply = json.dumps({"real": True, "failing_test": "x" * 301, "recommendation": "fix it"})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_control_char_in_recommendation_raises() -> None:
    """A control character in recommendation raises ValueError."""
    reply = json.dumps({"real": True, "failing_test": "", "recommendation": "fix\x01it"})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_newline_allowed_in_recommendation() -> None:
    """A newline in recommendation is allowed."""
    reply = json.dumps({"real": True, "failing_test": "", "recommendation": "fix\nit"})
    result = parse_verdict(reply)
    assert result.recommendation == "fix\nit"


def test_failing_test_is_string() -> None:
    """A non-string failing_test raises ValueError."""
    reply = json.dumps({"real": True, "failing_test": 123, "recommendation": "fix it"})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_recommendation_is_string() -> None:
    """A non-string recommendation raises ValueError."""
    reply = json.dumps({"real": True, "failing_test": "", "recommendation": 123})
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_text_outside_fence_raises() -> None:
    """Text outside a code fence raises ValueError."""
    reply = "hello\n```json\n" + _valid_json() + "\n```\nworld"
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_text_after_bare_object_raises() -> None:
    """Text after a bare JSON object raises ValueError."""
    reply = _valid_json() + " extra"
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_non_object_json_raises() -> None:
    """A JSON array raises ValueError."""
    reply = "[1, 2, 3]"
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_invalid_json_raises() -> None:
    """Invalid JSON raises ValueError."""
    reply = "{not valid json}"
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_verdict_strips_strings() -> None:
    """parse_verdict strips whitespace from failing_test and recommendation."""
    reply = json.dumps(
        {
            "real": True,
            "failing_test": "  tests/foo.py::test_bar  ",
            "recommendation": "  fix it  ",
        }
    )
    result = parse_verdict(reply)
    assert result.failing_test == "tests/foo.py::test_bar"
    assert result.recommendation == "fix it"


# ── proven_test ───────────────────────────────────────────────────


def test_proven_test_match() -> None:
    """A matching verdict returns the failing test."""
    finding = _make_finding(location="src/a.py:10", evidence=("src/a.py:10::test_foo",))
    verdict = Verdict(real=True, failing_test="src/a.py:10::test_foo", recommendation="fix it")
    assert proven_test(finding, verdict) == "src/a.py:10::test_foo"


def test_proven_test_mypy_finding_no_match() -> None:
    """A mypy finding whose evidence line the model repeats gives empty."""
    finding = _make_finding(
        location="a.py:3",
        evidence=("a.py:3: error: x::y  [misc]",),
    )
    verdict = Verdict(
        real=True,
        failing_test="a.py:3: error: x::y  [misc]",
        recommendation="fix it",
    )
    assert proven_test(finding, verdict) == ""


def test_proven_test_scanner_did_not_list() -> None:
    """A test the scanner did not list gives empty."""
    finding = _make_finding(evidence=("other evidence",))
    verdict = Verdict(
        real=True,
        failing_test="tests/foo.py::test_bar",
        recommendation="fix it",
    )
    assert proven_test(finding, verdict) == ""


def test_proven_test_real_false() -> None:
    """Real false gives empty."""
    finding = _make_finding(location="src/a.py:10", evidence=("src/a.py:10::test_foo",))
    verdict = Verdict(real=False, failing_test="src/a.py:10::test_foo", recommendation="fix it")
    assert proven_test(finding, verdict) == ""


def test_proven_test_category_not_bug() -> None:
    """A category other than bug gives empty."""
    finding = _make_finding(category="style")
    verdict = Verdict(real=True, failing_test="src/a.py:10::test_foo", recommendation="fix it")
    assert proven_test(finding, verdict) == ""


# ── Hypothesis ────────────────────────────────────────────────────


@hypothesis.given(hypothesis.strategies.text(max_size=10_001))
def test_parse_verdict_either_verdict_or_value_error(reply: str) -> None:
    """Any text gives a Verdict or ValueError, nothing else."""
    try:
        result = parse_verdict(reply)
        assert isinstance(result, Verdict)
        assert isinstance(result.real, bool)
        assert isinstance(result.failing_test, str)
        assert isinstance(result.recommendation, str)
    except ValueError:
        pass
    except RecursionError:
        pytest.fail("RecursionError should be converted to ValueError")
