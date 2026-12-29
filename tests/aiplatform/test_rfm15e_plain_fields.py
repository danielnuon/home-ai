"""Tests for surrogate rejection and fixed error messages in triage_reply."""

import json

import pytest

from aiplatform.jobs.triage_reply import parse_verdict


def _make_reply(real: bool, failing_test: str, recommendation: str) -> str:
    """Build a JSON reply string with json.dumps."""
    return json.dumps(
        {"real": real, "failing_test": failing_test, "recommendation": recommendation}
    )


# ── Surrogate codepoint rejection ─────────────────────────────────────

_HIGH_SURROGATE = chr(0xD800)
_LOW_SURROGATE = chr(0xDFFF)


def test_failing_test_rejects_high_surrogate() -> None:
    """A high surrogate in failing_test is rejected."""
    reply = _make_reply(True, _HIGH_SURROGATE + "test", "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_failing_test_rejects_low_surrogate() -> None:
    """A low surrogate in failing_test is rejected."""
    reply = _make_reply(True, _LOW_SURROGATE + "test", "ok")
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_recommendation_rejects_high_surrogate() -> None:
    """A high surrogate in recommendation is rejected."""
    reply = _make_reply(True, "", "test" + _HIGH_SURROGATE)
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_recommendation_rejects_low_surrogate() -> None:
    """A low surrogate in recommendation is rejected."""
    reply = _make_reply(True, "", "test" + _LOW_SURROGATE)
    with pytest.raises(ValueError):
        parse_verdict(reply)


# ── Non-BMP emoji round-trip ──────────────────────────────────────────

_EMOJI = chr(0x1F600)  # 😀


def test_non_bmp_emoji_round_trips() -> None:
    """A real non-BMP emoji round-trips through parse_verdict."""
    reply = _make_reply(True, "", _EMOJI + " smile")
    v = parse_verdict(reply)
    assert v.recommendation == _EMOJI + " smile"


# ── Extra key with fixed error message ────────────────────────────────

_MARKER = "SYNTHETIC_MARKER"


def test_extra_key_has_fixed_error() -> None:
    """An extra key raises ValueError without the key name in the message."""
    reply = json.dumps(
        {
            "real": True,
            "failing_test": "",
            "recommendation": "ok",
            "extra": _MARKER,
        }
    )
    with pytest.raises(ValueError) as exc:
        parse_verdict(reply)
    assert _MARKER not in str(exc.value)


def test_extra_key_message_is_fixed() -> None:
    """The extra-key error message is a fixed string."""
    reply = json.dumps(
        {
            "real": True,
            "failing_test": "",
            "recommendation": "ok",
            "extra": "x",
        }
    )
    with pytest.raises(ValueError) as exc:
        parse_verdict(reply)
    assert str(exc.value) == "invalid keys"


# ── Missing key with fixed error message ──────────────────────────────


def test_missing_key_has_fixed_error() -> None:
    """A missing key raises ValueError without the key name in the message."""
    reply = json.dumps(
        {
            "real": True,
            "failing_test": "",
        }
    )
    with pytest.raises(ValueError) as exc:
        parse_verdict(reply)
    assert "recommendation" not in str(exc.value)


def test_missing_key_message_is_fixed() -> None:
    """The missing-key error message is a fixed string."""
    reply = json.dumps(
        {
            "real": True,
            "failing_test": "",
        }
    )
    with pytest.raises(ValueError) as exc:
        parse_verdict(reply)
    assert str(exc.value) == "invalid keys"


# ── Duplicate key with fixed error message ────────────────────────────


def test_duplicate_key_has_fixed_error() -> None:
    """A duplicate key raises ValueError without the key name in the message."""
    # Use raw JSON string to get duplicate keys
    reply = '{"real": true, "failing_test": "", "recommendation": "ok", "real": false}'
    with pytest.raises(ValueError) as exc:
        parse_verdict(reply)
    assert _MARKER not in str(exc.value)


def test_duplicate_key_message_is_fixed() -> None:
    """The duplicate-key error message is a fixed string."""
    reply = '{"real": true, "failing_test": "", "recommendation": "ok", "real": false}'
    with pytest.raises(ValueError) as exc:
        parse_verdict(reply)
    assert str(exc.value) == "duplicate key"
