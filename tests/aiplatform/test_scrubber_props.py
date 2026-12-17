"""Property tests for the outgoing-prompt scrubber (spec v2 §4.3)."""

import string

from hypothesis import given
from hypothesis import strategies as st

from aiplatform.inference.scrubber import MAX_CHARS, scan


@given(st.text(max_size=500))
def test_scan_never_raises_and_findings_valid(text: str) -> None:
    """Scan never raises and every finding has valid positions."""
    result = scan(text)
    for f in result.findings:
        assert 0 <= f.start < f.end
    assert result.clear == (not result.findings)


@given(st.text(alphabet=string.ascii_letters + " .,", max_size=80))
def test_aws_key_embedded(t: str) -> None:
    """An embedded AWS key is always detected."""
    result = scan(t + " AKIAIOSFODNN7EXAMPLE " + t)
    assert not result.clear
    assert "aws_key" in result.kinds


@given(st.text(alphabet=string.ascii_letters + " .,", max_size=80))
def test_github_token_embedded(t: str) -> None:
    """An embedded GitHub token is always detected."""
    result = scan(t + " ghp_" + "a" * 36 + " " + t)
    assert not result.clear
    assert "github_token" in result.kinds


@given(st.text(alphabet=string.ascii_letters + " .,", max_size=80))
def test_private_key_embedded(t: str) -> None:
    """An embedded private key header is always detected."""
    result = scan(t + " -----BEGIN PRIVATE KEY----- " + t)
    assert not result.clear
    assert "private_key" in result.kinds


def test_zero_width_hiding() -> None:
    """Zero-width chars between key chars are still caught."""
    key = "AKIAIOSFODNN7EXAMPLE"
    hidden = "\u200b".join(key)
    result = scan(hidden)
    assert not result.clear
    assert "aws_key" in result.kinds


def test_card_number_luhn() -> None:
    """Valid card number is caught; Luhn-failing one is not."""
    result_valid = scan("4111 1111 1111 1111")
    assert not result_valid.clear
    assert "card_number" in result_valid.kinds

    result_invalid = scan("4111 1111 1111 1112")
    assert result_invalid.clear
    assert "card_number" not in result_invalid.kinds


def test_too_large() -> None:
    """Text exceeding MAX_CHARS is flagged as too_large."""
    result = scan("x" * (MAX_CHARS + 1))
    assert not result.clear
    assert "too_large" in result.kinds


def test_email_allowed_vs_not() -> None:
    """example.com emails are clear; pat@gmail.com is not."""
    result_allowed = scan("user@example.com")
    assert result_allowed.clear

    result_not_allowed = scan("pat@gmail.com")
    assert not result_not_allowed.clear
    assert "email" in result_not_allowed.kinds


def test_known_name_case_insensitive() -> None:
    """A known name is caught regardless of case."""
    result = scan("PAT DOE", known_names=("Pat Doe",))
    assert not result.clear
    assert "known_name" in result.kinds
