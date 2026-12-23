"""Tests for main_watch.since_last_green — malformed parent id detection.

Exercises: malformed parent ids (wrong length, non-hex, non-lowercase),
all-zero parent id, and a green root row returning ().
"""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
main_watch = importlib.import_module("main_watch")

HEAD = "a" * 40


def _row(cid: str, parent: str, state: str) -> tuple[str, str, str]:
    return (cid, parent, state)


class TestMalformedParentIds:
    """Each malformed parent must raise ValueError with 'Bad parent id'."""

    @pytest.mark.parametrize(
        "parent",
        [
            "b" * 39,  # too short
            "b" * 41,  # too long
            "g" * 40,  # not hex
            "B" * 40,  # not lowercase hex
        ],
    )
    def test_bad_parent_id(self, parent: str) -> None:
        """Malformed parent ids raise ValueError with 'Bad parent id'."""
        rows = [_row(HEAD, parent, "red")]
        with pytest.raises(ValueError, match="Bad parent id"):
            main_watch.since_last_green(rows, HEAD)

    def test_all_zero_parent_id(self) -> None:
        """All-zero parent id raises ValueError with 'All-zero parent id'."""
        parent = "0" * 40
        rows = [_row(HEAD, parent, "red")]
        with pytest.raises(ValueError, match="All-zero parent id"):
            main_watch.since_last_green(rows, HEAD)

    def test_green_root_returns_empty(self) -> None:
        """Green root row returns empty tuple."""
        rows = [_row(HEAD, "", "green")]
        result = main_watch.since_last_green(rows, HEAD)
        assert result == ()
