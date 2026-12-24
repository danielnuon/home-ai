"""Tests for scripts/local-coder/host_stats.py.

Verifies parse_pressure_level, parse_swap_used_mb, and read_host
with a fake subprocess.run callable.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Import the module under test via importlib after adjusting sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import importlib

host_stats = importlib.import_module("host_stats")


# ---------------------------------------------------------------------------
# parse_pressure_level
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1\n", 1),
        ("2", 2),
        ("4", 4),
        ("3", None),
        ("", None),
        ("x", None),
    ],
)
def test_parse_pressure_level(text: str, expected: int | None) -> None:
    """parse_pressure_level returns the correct value for various inputs."""
    assert host_stats.parse_pressure_level(text) == expected


# ---------------------------------------------------------------------------
# parse_swap_used_mb
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "total = 2048.00M  used = 1234.50M  free = 813.50M  (encrypted)",
            1234.5,
        ),
        ("used = 1.50G", 1536.0),
        ("used = 0.00M", 0.0),
        ("nothing", None),
    ],
)
def test_parse_swap_used_mb(text: str, expected: float | None) -> None:
    """parse_swap_used_mb returns the correct value for various inputs."""
    assert host_stats.parse_swap_used_mb(text) == expected


# ---------------------------------------------------------------------------
# read_host
# ---------------------------------------------------------------------------


def test_read_host_both_values() -> None:
    """read_host returns both values when the fake run succeeds."""
    fake_run = MagicMock()

    pressure_proc = MagicMock()
    pressure_proc.returncode = 0
    pressure_proc.stdout = "1\n"

    swap_proc = MagicMock()
    swap_proc.returncode = 0
    swap_proc.stdout = "total = 2048.00M  used = 1234.50M  free = 813.50M  (encrypted)"

    fake_run.side_effect = [pressure_proc, swap_proc]

    result = host_stats.read_host(run=fake_run)
    assert result["pressure_level"] == 1
    assert result["swap_used_mb"] == 1234.5


def test_read_host_oserror_both_none() -> None:
    """read_host returns both None when the fake run raises OSError."""
    fake_run = MagicMock(side_effect=OSError("device busy"))

    result = host_stats.read_host(run=fake_run)
    assert result["pressure_level"] is None
    assert result["swap_used_mb"] is None


def test_read_host_swap_returncode_1() -> None:
    """read_host returns swap None and pressure set when swap command fails."""
    fake_run = MagicMock()

    pressure_proc = MagicMock()
    pressure_proc.returncode = 0
    pressure_proc.stdout = "2\n"

    swap_proc = MagicMock()
    swap_proc.returncode = 1
    swap_proc.stdout = ""

    fake_run.side_effect = [pressure_proc, swap_proc]

    result = host_stats.read_host(run=fake_run)
    assert result["pressure_level"] == 2
    assert result["swap_used_mb"] is None
