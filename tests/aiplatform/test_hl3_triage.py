"""Tests for load_infra_patterns and triage in scripts/local-coder/heal.py."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))  # integrator imports its siblings by name

import heal  # noqa: E402


def test_load_infra_patterns_skips_comments_and_blanks() -> None:
    """Comments, blank lines and surrounding spaces are skipped."""
    text = """# comment

   # indented comment

network is unreachable

   connection refused
"""
    result = heal.load_infra_patterns(text)
    assert result == ["network is unreachable", "connection refused"]


def test_load_infra_patterns_lowercased_in_file_order() -> None:
    """Patterns come back lowercased in file order."""
    text = "Connection Refused\nNETWORK IS UNREACHABLE"
    result = heal.load_infra_patterns(text)
    assert result == ["connection refused", "network is unreachable"]


def test_load_infra_patterns_deduplicates() -> None:
    """'Connection Refused' twice keeps one."""
    text = "Connection Refused\nconnection refused"
    result = heal.load_infra_patterns(text)
    assert result == ["connection refused"]


def test_load_infra_patterns_short_pattern_raises() -> None:
    """A 3-character pattern on line 4 raises ValueError whose message contains 'line 4'."""
    text = "aaaa\nbbbb\ncccc\nabc\ndddd"
    with pytest.raises(ValueError) as exc_info:
        heal.load_infra_patterns(text)
    assert "line 4" in str(exc_info.value)


def test_triage_infra_match() -> None:
    """triage('...Connection refused by host', ['connection refused']) is 'infra'."""
    result = heal.triage("Connection refused by host", ["connection refused"])
    assert result == "infra"


def test_triage_unrelated_output() -> None:
    """Unrelated output is 'real'."""
    result = heal.triage("AssertionError: 1 != 2", ["connection refused"])
    assert result == "real"


def test_triage_empty_patterns() -> None:
    """An empty pattern list always gives 'real'."""
    result = heal.triage("Connection refused by host", [])
    assert result == "real"


def test_triage_real_file_unable_to_locate_package() -> None:
    """'E: Unable to locate package fonts-unifont' is 'infra'."""
    result = heal.triage("E: Unable to locate package fonts-unifont", ["unable to locate package"])
    assert result == "infra"


def test_triage_real_file_assertion_error() -> None:
    """'AssertionError: 1 != 2' is 'real'."""
    result = heal.triage("AssertionError: 1 != 2", ["unable to locate package"])
    assert result == "real"


def test_load_infra_patterns_real_file_returns_12() -> None:
    """load_infra_patterns accepts config/factory/infra_patterns.txt and returns 12 patterns."""
    infra_path = Path(__file__).resolve().parents[2] / "config" / "factory" / "infra_patterns.txt"
    text = infra_path.read_text()
    result = heal.load_infra_patterns(text)
    assert len(result) == 12
