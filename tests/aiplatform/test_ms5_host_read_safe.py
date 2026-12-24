"""Tests for host_stats safety: odd output must never stop the queue.

Verifies that parse_swap_used_mb and read_host handle malformed or
unexpected input without raising exceptions.
"""

import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest

# Import the module under test via importlib after adjusting sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import importlib

host_stats = importlib.import_module("host_stats")


# ---------------------------------------------------------------------------
# parse_swap_used_mb — malformed / edge-case inputs
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("used = ", None),
        ("used = 1234,50M", None),
        ("used = -M", None),
        ("used = 5K", None),
        ("used = 1.2.3M", None),
        ("used = M", None),
        ("unused = 5.00M", None),
        ("used = 12M", 12.0),
        ("total = 9.00G  used = 2.00G  free = 7.00G", 2048.0),
    ],
)
def test_parse_swap_used_mb_edge_cases(text: str, expected: float | None) -> None:
    """parse_swap_used_mb returns None for malformed input, correct value otherwise."""
    assert host_stats.parse_swap_used_mb(text) == expected


# ---------------------------------------------------------------------------
# read_host — fake run returning "used = " (no match)
# ---------------------------------------------------------------------------


def test_read_host_used_equals_no_match() -> None:
    """read_host returns both None when fake run returns 'used = ' for both commands."""
    fake_run = MagicMock()

    proc1 = MagicMock()
    proc1.returncode = 0
    proc1.stdout = "used = "

    proc2 = MagicMock()
    proc2.returncode = 0
    proc2.stdout = "used = "

    fake_run.side_effect = [proc1, proc2]

    result = host_stats.read_host(run=fake_run)
    assert result["pressure_level"] is None
    assert result["swap_used_mb"] is None


# ---------------------------------------------------------------------------
# read_host — UnicodeDecodeError
# ---------------------------------------------------------------------------


def test_read_host_unicode_decode_error() -> None:
    """read_host returns both None when fake run raises UnicodeDecodeError."""
    fake_run = MagicMock()
    fake_run.side_effect = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "x")

    result = host_stats.read_host(run=fake_run)
    assert result["pressure_level"] is None
    assert result["swap_used_mb"] is None


# ---------------------------------------------------------------------------
# read_host — subprocess.TimeoutExpired
# ---------------------------------------------------------------------------


def test_read_host_timeout_expired() -> None:
    """read_host returns both None when fake run raises TimeoutExpired."""
    fake_run = MagicMock()
    fake_run.side_effect = subprocess.TimeoutExpired("sysctl", 5)

    result = host_stats.read_host(run=fake_run)
    assert result["pressure_level"] is None
    assert result["swap_used_mb"] is None


# ---------------------------------------------------------------------------
# read_host — verify commands and timeout
# ---------------------------------------------------------------------------


def test_read_host_commands_and_timeout() -> None:
    """The two commands are exactly as expected, each with timeout=5."""
    fake_run = MagicMock()

    pressure_proc = MagicMock()
    pressure_proc.returncode = 0
    pressure_proc.stdout = "1\n"

    swap_proc = MagicMock()
    swap_proc.returncode = 0
    swap_proc.stdout = "used = 12M"

    fake_run.side_effect = [pressure_proc, swap_proc]

    host_stats.read_host(run=fake_run)

    expected_calls = [
        call(
            ["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        ),
        call(
            ["sysctl", "-n", "vm.swapusage"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        ),
    ]
    fake_run.assert_has_calls(expected_calls)
