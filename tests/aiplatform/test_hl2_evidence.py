"""Tests for the evidence function in scripts/local-coder/heal.py."""

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import heal  # noqa: E402

OUTPUT_CAP = heal.OUTPUT_CAP


def redact_uppercase(text: str) -> str:
    """Redact by upper-casing."""
    return text.upper()


def redact_secret(text: str) -> str:
    """Redact by replacing 'secret' with '[r]'."""
    return text.replace("secret", "[r]")


def test_short_output_head_and_tail():
    """A short output (under OUTPUT_CAP) gives head == redact(output) and tail == ''."""
    output = "short output"
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output=output,
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    assert result["head"] == redact_uppercase(output)
    assert result["tail"] == ""


def test_long_output_head_and_tail():
    """An output of OUTPUT_CAP + 10 characters gives head and tail.

    Both are passed through redact.
    """
    output = "x" * (OUTPUT_CAP + 10)
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output=output,
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    assert result["head"] == redact_uppercase(output[:OUTPUT_CAP])
    assert result["tail"] == redact_uppercase(output[-OUTPUT_CAP:])


def test_first_error_picks_E_line():
    """first_error picks 'E   assert 1 == 2' over an earlier plain line."""
    output = "some plain line\nE   assert 1 == 2\nmore lines"
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output=output,
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    assert result["first_error"] == "E   ASSERT 1 == 2"


def test_first_error_picks_error_or_failed():
    """first_error picks a line containing 'ERROR' or 'Failed' (case-insensitive)."""
    output = "some plain line\n  error: something broke\nmore lines"
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output=output,
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    assert result["first_error"] == "ERROR: SOMETHING BROKE"


def test_first_error_fallback_first_nonblank():
    """first_error falls back to the first non-blank line."""
    output = "\n\nsome non-blank line\nmore lines"
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output=output,
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    assert result["first_error"] == "SOME NON-BLANK LINE"


def test_first_error_blank_output():
    """first_error is '' for blank output."""
    output = ""
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output=output,
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    assert result["first_error"] == ""


def test_first_error_redacted():
    """first_error is redacted."""
    output = "E   assert secret == 1"
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output=output,
        commit="abc123",
        now=now,
        redact=redact_secret,
    )
    assert result["first_error"] == "E   assert [r] == 1"


def test_signature_uses_unredacted_line():
    """Signature uses the unredacted line.

    Equal to heal.signature(check, line) even when redact changes the line.
    """
    output = "E   assert secret == 1"
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output=output,
        commit="abc123",
        now=now,
        redact=redact_secret,
    )
    assert result["signature"] == heal.signature("ruff", "E   assert secret == 1")


def test_time_is_isoformat():
    """Time is now.isoformat() for a timezone-aware datetime."""
    now = datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output="output",
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    assert result["time"] == now.isoformat()


def test_version_is_1():
    """Version is 1."""
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output="output",
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    assert result["version"] == 1


def test_keys_are_exactly_ten():
    """The keys are exactly the documented ten."""
    now = datetime.now(UTC)
    result = heal.evidence(
        check="ruff",
        command="ruff check",
        exit_code=1,
        output="output",
        commit="abc123",
        now=now,
        redact=redact_uppercase,
    )
    expected_keys = {
        "version",
        "check",
        "command",
        "exit_code",
        "first_error",
        "head",
        "tail",
        "commit",
        "time",
        "signature",
    }
    assert set(result.keys()) == expected_keys


def test_evidence_requires_keyword_only_command():
    """Evidence takes command onwards as keyword-only arguments.

    Calling it with all positional raises TypeError.
    """
    now = datetime.now(UTC)
    with pytest.raises(TypeError):
        heal.evidence("ruff", "ruff check", 1, "output", "abc123", now, redact_uppercase)
