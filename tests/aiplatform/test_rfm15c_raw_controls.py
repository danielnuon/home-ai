"""Tests for raw control-character rejection in triage_reply fields."""

import json

import pytest

from aiplatform.jobs.triage_reply import parse_verdict


def _make_reply(real: bool, failing_test: str, recommendation: str) -> str:
    """Build a JSON reply string with json.dumps."""
    return json.dumps(
        {"real": real, "failing_test": failing_test, "recommendation": recommendation}
    )


# ── Control characters at start, end and middle ───────────────────────

# Characters from _CONTROL regex: \x00-\x09, \x0b-\x1f, \x7f-\x9f,
# \u200e, \u200f, \u2028-\u202e, \u2066-\u2069
_CONTROL_CHARS = [
    "\x00",  # NUL
    "\x09",  # tab
    "\x0b",  # vertical tab
    "\x1f",  # unit separator
    "\x7f",  # DEL
    "\x80",  # pad
    "\x9f",  # application program command
    "\u200e",  # LRM
    "\u200f",  # RLM
    "\u2028",  # line separator
    "\u2029",  # paragraph separator
    "\u202e",  # RTL override
    "\u2066",  # LRI
    "\u2069",  # PDI
]

# Specific named controls for clarity
_NEL = "\u0085"  # next line
_CR = "\r"  # carriage return
_TAB = "\t"


@pytest.mark.parametrize("ctrl", _CONTROL_CHARS)
def test_failing_test_rejects_control_at_start(ctrl: str) -> None:
    """A control character at the start of failing_test is rejected."""
    reply = _make_reply(True, ctrl + "test", "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


@pytest.mark.parametrize("ctrl", _CONTROL_CHARS)
def test_failing_test_rejects_control_at_end(ctrl: str) -> None:
    """A control character at the end of failing_test is rejected."""
    reply = _make_reply(True, "test" + ctrl, "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


@pytest.mark.parametrize("ctrl", _CONTROL_CHARS)
def test_failing_test_rejects_control_in_middle(ctrl: str) -> None:
    """A control character in the middle of failing_test is rejected."""
    reply = _make_reply(True, "te" + ctrl + "st", "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


@pytest.mark.parametrize("ctrl", _CONTROL_CHARS)
def test_recommendation_rejects_control_at_start(ctrl: str) -> None:
    """A control character at the start of recommendation is rejected."""
    reply = _make_reply(True, "", ctrl + "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


@pytest.mark.parametrize("ctrl", _CONTROL_CHARS)
def test_recommendation_rejects_control_at_end(ctrl: str) -> None:
    """A control character at the end of recommendation is rejected."""
    reply = _make_reply(True, "", "ok" + ctrl)
    with pytest.raises(ValueError):
        parse_verdict(reply)


@pytest.mark.parametrize("ctrl", _CONTROL_CHARS)
def test_recommendation_rejects_control_in_middle(ctrl: str) -> None:
    """A control character in the middle of recommendation is rejected."""
    reply = _make_reply(True, "", "o" + ctrl + "k")
    with pytest.raises(ValueError):
        parse_verdict(reply)


# ── Newline handling ──────────────────────────────────────────────────


def test_failing_test_rejects_lf() -> None:
    """A newline in failing_test is rejected."""
    reply = _make_reply(True, "te\nst", "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_failing_test_rejects_cr() -> None:
    """A carriage return in failing_test is rejected."""
    reply = _make_reply(True, "te\rst", "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_failing_test_rejects_crlf() -> None:
    """A CRLF in failing_test is rejected."""
    reply = _make_reply(True, "te\r\nst", "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_recommendation_accepts_internal_lf() -> None:
    """An internal LF in recommendation is accepted after strip."""
    rec = "first\nsecond"
    reply = _make_reply(True, "", rec)
    v = parse_verdict(reply)
    # strip removes leading/trailing whitespace including newlines
    assert v.recommendation == "first\nsecond"


def test_recommendation_strips_leading_trailing_lf() -> None:
    """Leading and trailing newlines are stripped from recommendation."""
    rec = "\n\nfirst\nsecond\n\n"
    reply = _make_reply(True, "", rec)
    v = parse_verdict(reply)
    assert v.recommendation == "first\nsecond"


# ── Plain spaces (allowed) ────────────────────────────────────────────


def test_failing_test_allows_plain_spaces() -> None:
    """Plain spaces in failing_test are allowed."""
    reply = _make_reply(True, "test case name", "ok")
    v = parse_verdict(reply)
    assert v.failing_test == "test case name"


def test_recommendation_allows_plain_spaces() -> None:
    """Plain spaces in recommendation are allowed."""
    reply = _make_reply(True, "", "this is a test recommendation")
    v = parse_verdict(reply)
    assert v.recommendation == "this is a test recommendation"


# ── Length limits at and beyond ───────────────────────────────────────


def test_failing_test_300_parses() -> None:
    """A failing_test of exactly 300 characters parses."""
    ft = "x" * 300
    reply = _make_reply(True, ft, "ok")
    v = parse_verdict(reply)
    assert v.failing_test == ft


def test_failing_test_301_rejected() -> None:
    """A failing_test of 301 characters is rejected."""
    ft = "x" * 301
    reply = _make_reply(True, ft, "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_recommendation_1000_parses() -> None:
    """A recommendation of exactly 1,000 characters parses."""
    rec = "x" * 1_000
    reply = _make_reply(True, "", rec)
    v = parse_verdict(reply)
    assert v.recommendation == rec


def test_recommendation_1001_rejected() -> None:
    """A recommendation of 1,001 characters is rejected."""
    rec = "x" * 1_001
    reply = _make_reply(True, "", rec)
    with pytest.raises(ValueError):
        parse_verdict(reply)
