"""Tests for main_watch.since_last_green — uninterrupted red window detection.

Exercises: one-shot iterable, mixed and all red, stale head, gaps, self parent,
cycle, malformed digest, duplicate, pending in and outside window, and a real
merge_policy.revert_plan call for mixed ownership and factory-only.
"""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
main_watch = importlib.import_module("main_watch")

HEAD = "a" * 40
GREEN = "b" * 40
RED1 = "c" * 40
RED2 = "d" * 40
RED3 = "e" * 40
PENDING = "f" * 40
OLDER = "1" * 40


def _row(cid: str, parent: str, state: str) -> tuple[str, str, str]:
    return (cid, parent, state)


class TestSinceLastGreen:
    """Basic validation and happy-path tests."""

    def test_empty_history_returns_none(self) -> None:
        """Empty history returns None (pause for evidence)."""
        assert main_watch.since_last_green([], HEAD) is None

    def test_head_mismatch_returns_none(self) -> None:
        """Stale head returns None."""
        rows = [_row(HEAD, "", "red")]
        assert main_watch.since_last_green(rows, "b" * 40) is None

    def test_green_head_returns_empty(self) -> None:
        """Green head returns () — nothing to revert."""
        rows = [_row(HEAD, "", "green")]
        assert main_watch.since_last_green(rows, HEAD) == ()

    def test_all_red_no_green_returns_none(self) -> None:
        """All red with no green returns None."""
        rows = [
            _row(HEAD, RED2, "red"),
            _row(RED2, RED1, "red"),
            _row(RED1, OLDER, "red"),
        ]
        assert main_watch.since_last_green(rows, HEAD) is None

    def test_mixed_red_and_green(self) -> None:
        """Mixed: reds newer than nearest green, oldest first."""
        rows = [
            _row(HEAD, RED2, "red"),
            _row(RED2, GREEN, "red"),
            _row(GREEN, OLDER, "green"),
        ]
        result = main_watch.since_last_green(rows, HEAD)
        assert result == (RED2, HEAD)

    def test_no_green_returns_none(self) -> None:
        """No known green returns None."""
        rows = [_row(HEAD, RED1, "red"), _row(RED1, OLDER, "red")]
        assert main_watch.since_last_green(rows, HEAD) is None

    def test_pending_between_head_and_green_returns_none(self) -> None:
        """Pending in the window returns None."""
        rows = [
            _row(HEAD, PENDING, "red"),
            _row(PENDING, GREEN, "pending"),
            _row(GREEN, OLDER, "green"),
        ]
        assert main_watch.since_last_green(rows, HEAD) is None

    def test_pending_outside_window_ok(self) -> None:
        """Pending older than last green is ignored."""
        rows = [
            _row(HEAD, RED1, "red"),
            _row(RED1, GREEN, "red"),
            _row(GREEN, PENDING, "green"),
            _row(PENDING, OLDER, "pending"),
        ]
        result = main_watch.since_last_green(rows, HEAD)
        assert result == (RED1, HEAD)

    def test_self_parent_raises_value_error(self) -> None:
        """Self-parent raises ValueError."""
        rows = [_row(HEAD, HEAD, "red")]
        with pytest.raises(ValueError, match="Self-parent"):
            main_watch.since_last_green(rows, HEAD)

    def test_cycle_raises_value_error(self) -> None:
        """Reference back to a newer row raises ValueError."""
        rows = [
            _row(HEAD, RED1, "red"),
            _row(RED1, HEAD, "red"),
        ]
        with pytest.raises(ValueError, match="Reference to newer row"):
            main_watch.since_last_green(rows, HEAD)

    def test_bad_digest_raises_value_error(self) -> None:
        """Malformed digest raises ValueError."""
        rows = [_row("short", RED1, "red")]
        with pytest.raises(ValueError, match="Bad commit id"):
            main_watch.since_last_green(rows, HEAD)

    def test_all_zeros_raises_value_error(self) -> None:
        """All-zero digest raises ValueError."""
        rows = [_row("0" * 40, "", "red")]
        with pytest.raises(ValueError, match="All-zero commit id"):
            main_watch.since_last_green(rows, "0" * 40)

    def test_duplicate_id_raises_value_error(self) -> None:
        """Duplicate commit id raises ValueError."""
        rows = [
            _row(HEAD, RED1, "red"),
            _row(HEAD, OLDER, "red"),
        ]
        with pytest.raises(ValueError, match="Duplicate commit id"):
            main_watch.since_last_green(rows, HEAD)

    def test_unknown_state_raises_value_error(self) -> None:
        """Unknown state raises ValueError."""
        rows = [_row(HEAD, "", "yellow")]
        with pytest.raises(ValueError, match="Unknown state"):
            main_watch.since_last_green(rows, HEAD)

    def test_chain_break_raises_value_error(self) -> None:
        """Chain break raises ValueError."""
        # Row 0 parent is RED1, but row 1 id is NOT RED1 — chain break.
        rows = [
            _row(HEAD, RED1, "red"),
            _row(GREEN, OLDER, "red"),
        ]
        with pytest.raises(ValueError, match="Chain break"):
            main_watch.since_last_green(rows, HEAD)

    def test_one_shot_iterable(self) -> None:
        """Works with a one-shot generator."""

        def gen():
            yield _row(HEAD, RED1, "red")
            yield _row(RED1, GREEN, "red")
            yield _row(GREEN, OLDER, "green")

        result = main_watch.since_last_green(gen(), HEAD)
        assert result == (RED1, HEAD)

    def test_gap_in_reds_returns_none(self) -> None:
        """A non-red between head and green returns None."""
        rows = [
            _row(HEAD, RED1, "red"),
            _row(RED1, GREEN, "pending"),
            _row(GREEN, OLDER, "green"),
        ]
        assert main_watch.since_last_green(rows, HEAD) is None

    def test_revert_plan_factory_only(self) -> None:
        """revert_plan with factory-only ownership returns shas newest first."""
        from merge_policy import revert_plan

        rows = [
            _row(HEAD, RED2, "red"),
            _row(RED2, RED1, "red"),
            _row(RED1, GREEN, "red"),
            _row(GREEN, OLDER, "green"),
        ]
        result = main_watch.since_last_green(rows, HEAD)
        assert result == (RED1, RED2, HEAD)
        factory = {HEAD, RED2, RED1}
        shas, alert = revert_plan(result, factory)
        assert shas == [HEAD, RED2, RED1]
        assert alert is False

    def test_revert_plan_mixed_ownership(self) -> None:
        """revert_plan with mixed ownership returns empty and alerts."""
        from merge_policy import revert_plan

        rows = [
            _row(HEAD, RED2, "red"),
            _row(RED2, RED1, "red"),
            _row(RED1, GREEN, "red"),
            _row(GREEN, OLDER, "green"),
        ]
        result = main_watch.since_last_green(rows, HEAD)
        assert result == (RED1, RED2, HEAD)
        factory = {RED1}  # HEAD and RED2 not in factory
        shas, alert = revert_plan(result, factory)
        assert shas == []
        assert alert is True
