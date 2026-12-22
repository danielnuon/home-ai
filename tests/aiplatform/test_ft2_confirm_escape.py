"""Tests for merge_trace.mark_escapes — regression-test escape confirmation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

from merge_policy import MergeRecord

merge_trace = importlib.import_module("merge_trace")


def _record(
    sha: str = "abc123", escape: bool = False, risk: str = "R1", owner_tapped: bool = False
) -> MergeRecord:
    """Return a minimal MergeRecord."""
    return MergeRecord(
        sha=sha,
        item="feat-x",
        risk=risk,
        owner_tapped=owner_tapped,
        reverted=False,
        escape=escape,
    )


class TestExactOneZero:
    """Only (1, 0) establishes an escape."""

    def test_1_to_0_marks_escape(self) -> None:
        """1->0 probe marks the matching record."""
        history = [_record("abc123")]
        probes = {"abc123": (1, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is True

    def test_0_to_0_no_escape(self) -> None:
        """0->0 probe does not mark escape."""
        history = [_record("abc123")]
        probes = {"abc123": (0, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False

    def test_1_to_1_no_escape(self) -> None:
        """1->1 probe does not mark escape."""
        history = [_record("abc123")]
        probes = {"abc123": (1, 1)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False

    def test_2_to_0_no_escape(self) -> None:
        """2->0 probe does not mark escape."""
        history = [_record("abc123")]
        probes = {"abc123": (2, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False

    def test_5_to_0_no_escape(self) -> None:
        """5->0 probe does not mark escape."""
        history = [_record("abc123")]
        probes = {"abc123": (5, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False


class TestIntSubclass:
    """int subclasses are rejected by type(...) is int."""

    def test_old_is_int_subclass(self) -> None:
        """old_code as int subclass does not mark escape."""

        class MyInt(int):
            pass

        history = [_record("abc123")]
        probes = {"abc123": (MyInt(1), 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False

    def test_new_is_int_subclass(self) -> None:
        """new_code as int subclass does not mark escape."""

        class MyInt(int):
            pass

        history = [_record("abc123")]
        probes = {"abc123": (1, MyInt(0))}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False


class TestNonIntProbes:
    """Non-int probe values are ignored."""

    def test_true_to_false_no_escape(self) -> None:
        """True->False (bool) does not mark escape."""
        history = [_record("abc123")]
        probes = {"abc123": (True, False)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False

    def test_true_to_zero_no_escape(self) -> None:
        """True->0 (bool old) does not mark escape."""
        history = [_record("abc123")]
        probes = {"abc123": (True, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False

    def test_one_to_false_no_escape(self) -> None:
        """1->False (bool new) does not mark escape."""
        history = [_record("abc123")]
        probes = {"abc123": (1, False)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False


class TestMissingAndUnknown:
    """Missing or unknown probes have no effect."""

    def test_missing_probe_no_change(self) -> None:
        """SHA not in probes leaves escape unchanged."""
        history = [_record("abc123")]
        probes: dict[str, tuple[int, int]] = {}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False

    def test_unknown_sha_no_change(self) -> None:
        """Probe for a different SHA does not affect the record."""
        history = [_record("abc123")]
        probes = {"other": (1, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is False


class TestExistingEscape:
    """Pre-existing escape flag is preserved."""

    def test_existing_escape_preserved(self) -> None:
        """Record already marked escape stays escaped."""
        history = [_record("abc123", escape=True)]
        probes = {"abc123": (1, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].escape is True

    def test_existing_escape_other_fields_preserved(self) -> None:
        """Other fields are preserved when escape is set."""
        rec = MergeRecord(
            sha="abc123",
            item="feat-x",
            risk="R2",
            owner_tapped=True,
            reverted=True,
            escape=True,
        )
        history = [rec]
        probes = {"abc123": (1, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert result[0].sha == "abc123"
        assert result[0].item == "feat-x"
        assert result[0].risk == "R2"
        assert result[0].owner_tapped is True
        assert result[0].reverted is True
        assert result[0].escape is True


class TestImmutability:
    """Original records must not be mutated."""

    def test_original_unchanged(self) -> None:
        """Input history records are not modified."""
        rec = _record("abc123")
        history = [rec]
        probes = {"abc123": (1, 0)}
        merge_trace.mark_escapes(history, probes)
        assert rec.escape is False


class TestOrderPreserved:
    """Output order matches input order."""

    def test_order_preserved(self) -> None:
        """Records returned in same order as input."""
        history = [_record("a"), _record("b"), _record("c")]
        probes = {"b": (1, 0)}
        result = merge_trace.mark_escapes(history, probes)
        assert [r.sha for r in result] == ["a", "b", "c"]
        assert result[1].escape is True
        assert result[0].escape is False
        assert result[2].escape is False


class TestBrakeRegression:
    """R1 regression trips after clean seeds via brake."""

    def test_brake_trips_after_escape(self) -> None:
        """An escape in R1 history causes brake to engage."""
        from merge_policy import brake

        # Build history with an escape in R1
        recs = [
            _record("aaa", risk="R1", owner_tapped=True),
            _record("bbb", risk="R1", owner_tapped=True),
            _record("ccc", risk="R1", owner_tapped=True),
            _record("ddd", risk="R1", owner_tapped=True),
            _record("eee", risk="R1", owner_tapped=True),
            _record("fff", risk="R1", owner_tapped=True),
            _record("ggg", risk="R1", owner_tapped=True),
            _record("hhh", risk="R1", owner_tapped=True),
            _record("iii", risk="R1", owner_tapped=True),
            _record("jjj", risk="R1", owner_tapped=True),
            _record("kkk", risk="R1", owner_tapped=True),
            _record("lll", risk="R1", owner_tapped=True),
            _record("mmm", risk="R1", owner_tapped=True),
            _record("nnn", risk="R1", owner_tapped=True),
            _record("ooo", risk="R1", owner_tapped=True),
            _record("ppp", risk="R1", owner_tapped=True),
            _record("qqq", risk="R1", owner_tapped=True),
            _record("rrr", risk="R1", owner_tapped=True),
            _record("sss", risk="R1", owner_tapped=True),
            _record("ttt", risk="R1", owner_tapped=True),
        ]
        # Mark ttt as escape via mark_escapes
        probes = {"ttt": (1, 0)}
        original = [
            _record("aaa", risk="R1", owner_tapped=True),
            _record("bbb", risk="R1", owner_tapped=True),
            _record("ccc", risk="R1", owner_tapped=True),
            _record("ddd", risk="R1", owner_tapped=True),
            _record("eee", risk="R1", owner_tapped=True),
            _record("fff", risk="R1", owner_tapped=True),
            _record("ggg", risk="R1", owner_tapped=True),
            _record("hhh", risk="R1", owner_tapped=True),
            _record("iii", risk="R1", owner_tapped=True),
            _record("jjj", risk="R1", owner_tapped=True),
            _record("kkk", risk="R1", owner_tapped=True),
            _record("lll", risk="R1", owner_tapped=True),
            _record("mmm", risk="R1", owner_tapped=True),
            _record("nnn", risk="R1", owner_tapped=True),
            _record("ooo", risk="R1", owner_tapped=True),
            _record("ppp", risk="R1", owner_tapped=True),
            _record("qqq", risk="R1", owner_tapped=True),
            _record("rrr", risk="R1", owner_tapped=True),
            _record("sss", risk="R1", owner_tapped=True),
            _record("ttt", risk="R1", owner_tapped=True),
        ]
        recs = merge_trace.mark_escapes(original, probes)
        # Confirm original remains unchanged
        assert original[-1].escape is False

        # All seeded True (caught)
        seeded = [True] * 30

        braked, reason = brake(recs, seeded)
        assert braked is True
        assert "ttt" in reason
