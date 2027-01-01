"""Tests for slot_summary.summarize shape and immutability."""

import importlib
import sys
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_summary = importlib.import_module("slot_summary")


def test_n8_shape() -> None:
    """Require n=8 and comparable False for valid inputs."""
    start = datetime(2025, 1, 1, tzinfo=UTC)
    end = start + timedelta(hours=1)
    result = slot_summary.summarize(
        n=8,
        start=start,
        end=end,
        stable_since=start,
        attempts=iter([]),
        samples=iter([]),
        chats=iter([]),
        risks={},
    )
    assert result.n == 8
    assert result.comparable is False
    with pytest.raises(FrozenInstanceError):
        result.n = 9


def test_n9_rejects() -> None:
    """Require ValueError for n=9."""
    start = datetime(2025, 1, 1, tzinfo=UTC)
    end = start + timedelta(hours=1)
    with pytest.raises(ValueError):
        slot_summary.summarize(
            n=9,
            start=start,
            end=end,
            stable_since=start,
            attempts=iter([]),
            samples=iter([]),
            chats=iter([]),
            risks={},
        )
