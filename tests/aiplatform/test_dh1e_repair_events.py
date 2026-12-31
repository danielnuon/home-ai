"""Offline tests for repair_events.repair_history."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
repair_events = importlib.import_module("repair_events")


def _row(task: str, action_id: str, kind: str, children) -> dict:
    """Build a minimal event row."""
    return {"task": task, "action_id": action_id, "kind": kind, "children": children}


def _hex(n: int) -> str:
    """Return a 32-char hex string from an integer."""
    return format(n, "032x")


# ── valid cases ──────────────────────────────────────────────────────


class TestValidEvents:
    """Valid repair events produce correct edges and actions."""

    def test_empty(self) -> None:
        """Empty input yields two empty tuples."""
        edges, actions = repair_events.repair_history([])
        assert edges == ()
        assert actions == ()

    def test_single_retry(self) -> None:
        """A retry event with no children."""
        rows = [_row("task-a", _hex(1), "retry", [])]
        edges, actions = repair_events.repair_history(rows)
        assert edges == ()
        assert actions == (("task-a", _hex(1), "retry"),)

    def test_single_backoff(self) -> None:
        """A backoff event with no children."""
        rows = [_row("task-b", _hex(2), "backoff", [])]
        edges, actions = repair_events.repair_history(rows)
        assert edges == ()
        assert actions == (("task-b", _hex(2), "backoff"),)

    def test_repair_spec(self) -> None:
        """A repair_spec produces one (child, task) edge."""
        rows = [_row("task-a", _hex(3), "repair_spec", ["child-x"])]
        edges, actions = repair_events.repair_history(rows)
        assert edges == (("child-x", "task-a"),)
        assert actions == (("task-a", _hex(3), "repair_spec"),)

    def test_split(self) -> None:
        """A split produces two (child, task) edges."""
        rows = [_row("task-a", _hex(4), "split", ["child-x", "child-y"])]
        edges, actions = repair_events.repair_history(rows)
        assert edges == (("child-x", "task-a"), ("child-y", "task-a"))
        assert actions == (("task-a", _hex(4), "split"),)

    def test_mixed(self) -> None:
        """Mixed kinds in first-seen order."""
        rows = [
            _row("a", _hex(1), "retry", []),
            _row("a", _hex(2), "split", ["b", "c"]),
            _row("a", _hex(3), "repair_spec", ["d"]),
            _row("a", _hex(4), "backoff", []),
        ]
        edges, actions = repair_events.repair_history(rows)
        assert edges == (("b", "a"), ("c", "a"), ("d", "a"))
        assert actions == (
            ("a", _hex(1), "retry"),
            ("a", _hex(2), "split"),
            ("a", _hex(3), "repair_spec"),
            ("a", _hex(4), "backoff"),
        )

    def test_idempotent_repeated_row(self) -> None:
        """Identical repeated row for same action_id counts once."""
        row = _row("a", _hex(1), "retry", [])
        edges, actions = repair_events.repair_history([row, row, row])
        assert actions == (("a", _hex(1), "retry"),)
        assert edges == ()

    def test_different_action_same_task(self) -> None:
        """Different action_ids for the same task are all kept."""
        rows = [
            _row("a", _hex(1), "retry", []),
            _row("a", _hex(2), "retry", []),
        ]
        _edges, actions = repair_events.repair_history(rows)
        assert len(actions) == 2


# ── invalid cases ────────────────────────────────────────────────────

_INVALID_MSG = "invalid repair events"


class TestInvalidEvents:
    """Invalid rows must raise ValueError with the specified message."""

    @pytest.mark.parametrize(
        "row",
        [
            pytest.param(42, id="nonmapping_int"),
            pytest.param("string", id="nonmapping_str"),
            pytest.param([1, 2], id="nonmapping_list"),
            pytest.param(None, id="nonmapping_none"),
        ],
    )
    def test_nonmapping(self, row: object) -> None:
        """Non-mapping rows raise ValueError."""
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    @pytest.mark.parametrize(
        "row",
        [
            pytest.param(
                {"task": "a", "action_id": _hex(1), "kind": "retry"}, id="missing_children"
            ),
            pytest.param(
                {"task": "a", "action_id": _hex(1), "kind": "retry", "children": [], "extra": 1},
                id="extra_field",
            ),
        ],
    )
    def test_wrong_shape(self, row: dict) -> None:
        """Rows with wrong field set raise ValueError."""
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    @pytest.mark.parametrize(
        "task",
        [
            pytest.param("", id="empty_task"),
            pytest.param("A", id="uppercase_task"),
            pytest.param("-a", id="hyphen_start_task"),
            pytest.param("a\n", id="newline_task"),
            pytest.param("a b", id="space_task"),
            pytest.param(True, id="bool_task"),
            pytest.param(123, id="int_task"),
            pytest.param("a" * 65, id="long_task"),
        ],
    )
    def test_invalid_task(self, task: object) -> None:
        """Invalid task values raise ValueError."""
        row = _row(task, _hex(1), "retry", [])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    @pytest.mark.parametrize(
        "action_id",
        [
            pytest.param("0" * 32, id="zero_hex"),
            pytest.param("ABCD" + "0" * 28, id="uppercase_hex"),
            pytest.param("0" * 31, id="short_hex"),
            pytest.param("0" * 33, id="long_hex"),
            pytest.param("gggg" + "0" * 28, id="invalid_hex"),
            pytest.param(12345, id="int_hex"),
            pytest.param(True, id="bool_hex"),
        ],
    )
    def test_invalid_action_id(self, action_id: object) -> None:
        """Invalid action_id values raise ValueError."""
        row = _row("a", action_id, "retry", [])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    @pytest.mark.parametrize(
        "kind",
        [
            pytest.param("repair_spec_marker", id="marker_kind"),
            pytest.param("retry_spec", id="wrong_kind"),
            pytest.param("unknown", id="unknown_kind"),
            pytest.param(True, id="bool_kind"),
            pytest.param(123, id="int_kind"),
        ],
    )
    def test_invalid_kind(self, kind: object) -> None:
        """Invalid kind values raise ValueError."""
        row = _row("a", _hex(1), kind, [])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_self_child_split(self) -> None:
        """A child that equals the parent is rejected."""
        row = _row("a", _hex(1), "split", ["a", "b"])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_self_child_repair_spec(self) -> None:
        """A repair_spec child that equals the parent is rejected."""
        row = _row("a", _hex(1), "repair_spec", ["a"])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_equal_siblings(self) -> None:
        """Split with equal children is rejected."""
        row = _row("a", _hex(1), "split", ["x", "x"])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_child_minted_twice(self) -> None:
        """A child cannot be minted by two different actions."""
        rows = [
            _row("a", _hex(1), "split", ["x", "y"]),
            _row("b", _hex(2), "split", ["x", "z"]),
        ]
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history(rows)

    def test_wrong_length_split(self) -> None:
        """Split must have exactly two children."""
        row = _row("a", _hex(1), "split", ["x"])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_wrong_length_repair_spec(self) -> None:
        """repair_spec must have exactly one child."""
        row = _row("a", _hex(1), "repair_spec", ["x", "y"])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_retry_with_children(self) -> None:
        """retry must have empty children."""
        row = _row("a", _hex(1), "retry", ["x"])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_backoff_with_children(self) -> None:
        """backoff must have empty children."""
        row = _row("a", _hex(1), "backoff", ["x"])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_string_children(self) -> None:
        """children must be a list, not a string."""
        row = _row("a", _hex(1), "retry", "x")
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_int_children(self) -> None:
        """children list items must be strings."""
        row = _row("a", _hex(1), "split", [1, 2])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])

    def test_marker_in_id(self) -> None:
        """Task id with a marker character is rejected."""
        row = _row("a-b_c", _hex(1), "retry", [])
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history([row])


# ── repeated action_id tests ─────────────────────────────────────────


class TestRepeatedActionId:
    """Repeated action_id with different content must raise ValueError."""

    def _good_repair_spec(self) -> dict:
        """Return a valid repair_spec row."""
        return _row("task-a", _hex(1), "repair_spec", ["child-x"])

    def test_repeated_action_id_retry_no_children(self) -> None:
        """Repeated action_id with kind retry and no children raises."""
        rows = [
            self._good_repair_spec(),
            _row("task-a", _hex(1), "retry", []),
        ]
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history(rows)

    def test_repeated_action_id_another_child(self) -> None:
        """Repeated action_id with another child raises."""
        rows = [
            self._good_repair_spec(),
            _row("task-a", _hex(1), "repair_spec", ["child-y"]),
        ]
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history(rows)

    def test_repeated_action_id_another_task(self) -> None:
        """Repeated action_id with another task raises."""
        rows = [
            self._good_repair_spec(),
            _row("task-b", _hex(1), "repair_spec", ["child-x"]),
        ]
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history(rows)

    def test_repeated_action_id_children_zz(self) -> None:
        """Repeated action_id with children 'zz' raises."""
        rows = [
            self._good_repair_spec(),
            _row("task-a", _hex(1), "repair_spec", "zz"),
        ]
        with pytest.raises(ValueError, match=_INVALID_MSG):
            repair_events.repair_history(rows)

    def test_identical_row_twice_idempotent(self) -> None:
        """Identical row twice still gives one edge and one action."""
        row = self._good_repair_spec()
        edges, actions = repair_events.repair_history([row, row])
        assert edges == (("child-x", "task-a"),)
        assert actions == (("task-a", _hex(1), "repair_spec"),)


class TestInvalidInput:
    """Invalid inputs should raise ValueError."""

    def test_invalid_rows_types(self) -> None:
        """rows None, 42, '', b'' and {} each raise with match=r'^invalid repair events$'."""
        for val in [None, 42, "", b"", {}]:
            with pytest.raises(ValueError, match=r"^invalid repair events$"):
                repair_events.repair_history(val)

    def test_invalid_single_row_children(self) -> None:
        """A single repair_spec row with children None, 5 or 'zz' raises."""
        for children in [None, 5, "zz"]:
            rows = [_row("task-a", _hex(1), "repair_spec", children)]
            with pytest.raises(ValueError, match=r"^invalid repair events$"):
                repair_events.repair_history(rows)
