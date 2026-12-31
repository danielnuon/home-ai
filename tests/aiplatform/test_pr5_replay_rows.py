"""Tests for replay_report.tally."""

import copy
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import replay_report

IDS = ["a", "b", "c", "d"]


def _record(
    state: str, attempts: int = 1, history: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Build a task record with the given state, attempts and optional history."""
    rec: dict[str, Any] = {"state": state, "attempts": attempts}
    if history is not None:
        rec["history"] = history
    return rec


def _by_id(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Map task ids a, b, c, d to records."""
    return dict(zip(IDS, records, strict=False))


class TestTallyAllPassed:
    """All tasks passed at first try."""

    def test_all_review(self) -> None:
        """All review with attempts 1 returns (4, 4)."""
        records = [_record("review") for _ in IDS]
        assert replay_report.tally(IDS, _by_id(records)) == (4, 4)

    def test_all_done(self) -> None:
        """All done with attempts 1 returns (4, 4)."""
        records = [_record("done") for _ in IDS]
        assert replay_report.tally(IDS, _by_id(records)) == (4, 4)


class TestTallyOneFailed:
    """One task has attempts 2 so it did not pass at first try."""

    def test_one_attempts_2(self) -> None:
        """One with attempts 2 returns (3, 4)."""
        records = [_record("review") for _ in IDS]
        records[1]["attempts"] = 2
        assert replay_report.tally(IDS, _by_id(records)) == (3, 4)


class TestTallyHistory:
    """History entries affect whether a task passed at first try."""

    def test_history_ok_false_then_true(self) -> None:
        """attempts 1 with history [{ok: False}, {ok: True}] returns (3, 4)."""
        records = [_record("review", history=[{"ok": False}, {"ok": True}])] + [
            _record("review") for _ in IDS[1:]
        ]
        assert replay_report.tally(IDS, _by_id(records)) == (3, 4)

    def test_history_ok_false_infra_true(self) -> None:
        """[{ok: False, infra: True}, {ok: True}] returns (4, 4)."""
        records = [_record("review", history=[{"ok": False, "infra": True}, {"ok": True}])] + [
            _record("review") for _ in IDS[1:]
        ]
        assert replay_report.tally(IDS, _by_id(records)) == (4, 4)

    def test_history_empty_entry(self) -> None:
        """With [{}] returns (3, 4)."""
        records = [_record("review", history=[{}])] + [_record("review") for _ in IDS[1:]]
        assert replay_report.tally(IDS, _by_id(records)) == (3, 4)


class TestTallyStuck:
    """A stuck task stops further tasks from running."""

    def test_blocked(self) -> None:
        """a review, b blocked, c and d pending returns (1, 2)."""
        records = [_record("review"), _record("blocked"), _record("pending"), _record("pending")]
        assert replay_report.tally(IDS, _by_id(records)) == (1, 2)

    def test_cancelled(self) -> None:
        """a review, b cancelled, c and d pending returns (1, 2)."""
        records = [_record("review"), _record("cancelled"), _record("pending"), _record("pending")]
        assert replay_report.tally(IDS, _by_id(records)) == (1, 2)

    def test_superseded(self) -> None:
        """a review, b superseded, c and d pending returns (1, 2)."""
        records = [_record("review"), _record("superseded"), _record("pending"), _record("pending")]
        assert replay_report.tally(IDS, _by_id(records)) == (1, 2)

    def test_a_blocked_rest_pending(self) -> None:
        """a blocked with attempts 1, the rest pending returns (0, 1)."""
        records = [
            _record("blocked", 1),
            _record("pending"),
            _record("pending"),
            _record("pending"),
        ]
        assert replay_report.tally(IDS, _by_id(records)) == (0, 1)


class TestTallyNotFinished:
    """Item not finished when not all tasks have ended and none is stuck."""

    def test_running_and_pending(self) -> None:
        """One running, one pending, rest review returns None."""
        records = [_record("running"), _record("pending"), _record("review"), _record("review")]
        assert replay_report.tally(IDS, _by_id(records)) is None


class TestTallyEdgeCases:
    """Edge cases: missing records, empty ids."""

    def test_missing_record(self) -> None:
        """A missing record returns None."""
        records = [_record("review"), _record("review"), _record("review"), _record("review")]
        by_id = _by_id(records)
        del by_id["c"]
        assert replay_report.tally(IDS, by_id) is None

    def test_missing_record_with_stuck(self) -> None:
        """A missing record returns None even when another is blocked."""
        records = [_record("review"), _record("blocked"), _record("review"), _record("review")]
        by_id = _by_id(records)
        del by_id["d"]
        assert replay_report.tally(IDS, by_id) is None

    def test_no_ids(self) -> None:
        """No ids returns None."""
        assert replay_report.tally([], {}) is None


class TestTallyUnchanged:
    """Records must not be mutated by tally."""

    def test_records_unchanged(self) -> None:
        """The records are unchanged afterwards."""
        records = [
            _record("review", 1, [{"ok": False, "infra": True}]),
            _record("done", 1),
            _record("review", 2),
            _record("review", 1),
        ]
        original = copy.deepcopy(records)
        replay_report.tally(IDS, _by_id(records))
        assert records == original
