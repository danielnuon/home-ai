"""Tests for rejecting mixed or malformed origin records before considering an approval.

Verifies that ``_review_snapshot`` raises ValueError for contradictory duplicate
non-candidate ids, malformed origin fields, and other ambiguous snapshot inputs.
"""

from pathlib import Path

import pytest

from tests.aiplatform.test_ad11_verdict_binding import (
    _make_row,
    _write_status,
    integrator,
)


class TestAmbiguousDuplicateIds:
    """Reject contradictory duplicate non-candidate ids with an approved child."""

    def test_duplicate_id_with_review_none_and_done(self, tmp_path: Path) -> None:
        """A review parent with review=None and a done copy raise ValueError."""
        rows = [
            _make_row("dup-1", state="review", review=None),
            _make_row("dup-1", state="done"),
            _make_row("child-1", depends_on=["dup-1"]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_duplicate_id_done_then_review_none(self, tmp_path: Path) -> None:
        """Same duplicate reversed: done copy first, review parent second."""
        rows = [
            _make_row("dup-1", state="done"),
            _make_row("dup-1", state="review", review=None),
            _make_row("child-1", depends_on=["dup-1"]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_duplicate_predecessor_replaced_by_child(self, tmp_path: Path) -> None:
        """Duplicate id where predecessor replaced_by points at the child in only one row."""
        rows = [
            _make_row("dup-2", state="review", review=None),
            _make_row("dup-2", state="done", replaced_by=["child-2"]),
            _make_row("child-2", depends_on=["dup-2"]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)


class TestMalformedOriginFields:
    """Reject snapshot rows with malformed origin fields."""

    def test_depends_on_as_string(self, tmp_path: Path) -> None:
        """depends_on as a string instead of a list raises ValueError."""
        row = _make_row("bad-1", depends_on="parent-1")
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_replaced_by_as_string(self, tmp_path: Path) -> None:
        """replaced_by as a string instead of a list raises ValueError."""
        row = _make_row("bad-2", replaced_by="other-1")
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_depends_on_list_with_non_string(self, tmp_path: Path) -> None:
        """depends_on list with a non-string element raises ValueError."""
        row = _make_row("bad-3", depends_on=["valid", 42])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_from_atlas_as_integer(self, tmp_path: Path) -> None:
        """from_atlas equal to integer 0 rather than bool raises ValueError."""
        row = _make_row("bad-4", from_atlas=0)
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_work_item_as_list(self, tmp_path: Path) -> None:
        """work_item supplied as a list instead of a string raises ValueError."""
        row = _make_row("bad-5", work_item=["item-1", "item-2"])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_empty_work_item_list(self, tmp_path: Path) -> None:
        """An empty list for work_item raises ValueError; it must be None or a string."""
        row = _make_row("bad-6", work_item=[])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_work_item_empty_string(self, tmp_path: Path) -> None:
        """An empty-string work_item raises ValueError."""
        row = _make_row("bad-7", work_item="")
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_work_item_surrounding_spaces(self, tmp_path: Path) -> None:
        """A work_item with surrounding spaces raises ValueError."""
        row = _make_row("bad-8", work_item="  item  ")
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_work_item_trailing_newline(self, tmp_path: Path) -> None:
        """A work_item with a trailing newline raises ValueError."""
        row = _make_row("bad-9", work_item="item\n")
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_depends_on_noncanonical_trailing_space(self, tmp_path: Path) -> None:
        """A depends_on id with trailing space raises ValueError."""
        row = _make_row("bad-10", depends_on=["atlas-child "])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_depends_on_empty_string(self, tmp_path: Path) -> None:
        """An empty-string element in depends_on raises ValueError."""
        row = _make_row("bad-11", depends_on=[""])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_replaced_by_noncanonical_trailing_space(self, tmp_path: Path) -> None:
        """A replaced_by id with trailing space raises ValueError."""
        row = _make_row("bad-12", replaced_by=["atlas-child "])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_replaced_by_empty_string(self, tmp_path: Path) -> None:
        """An empty-string element in replaced_by raises ValueError."""
        row = _make_row("bad-13", replaced_by=[""])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_depends_on_blank_predecessor(self, tmp_path: Path) -> None:
        """A blank predecessor id in depends_on raises ValueError."""
        row = _make_row("bad-14", depends_on=["   "])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_depends_on_non_string(self, tmp_path: Path) -> None:
        """A non-string predecessor id in depends_on raises ValueError."""
        row = _make_row("bad-15", depends_on=[123])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_depends_on_invalid_noncandidate(self, tmp_path: Path) -> None:
        """An invalid non-candidate predecessor id in depends_on raises ValueError."""
        rows = [
            _make_row("ok-4", depends_on=["not-a-candidate"]),
            _make_row("not-a-candidate", state="done", review=None, depends_on=["atlas-parent "]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    def test_replaced_by_invalid_noncandidate(self, tmp_path: Path) -> None:
        """An invalid non-candidate predecessor id in replaced_by raises ValueError."""
        rows = [
            _make_row("ok-5", replaced_by=["not-a-candidate"]),
            _make_row("not-a-candidate", state="done", review=None, replaced_by=["ok-5 "]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)

    @pytest.mark.parametrize(
        "invalid_id",
        [None, 7, "", "ends-with-space "],
    )
    def test_invalid_id_in_done_row(self, tmp_path: Path, invalid_id) -> None:
        """A done row with an invalid id raises ValueError."""
        rows = [
            _make_row("ok-7", state="review", review="approve"),
            _make_row(invalid_id, state="done"),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)


class TestValidOriginFields:
    """Accept valid None, empty lists, and bool False for origin fields."""

    def test_none_absent_fields(self, tmp_path: Path) -> None:
        """None for absent origin fields should allow ordinary work."""
        row = _make_row("ok-1", depends_on=None, replaced_by=None, from_atlas=None)
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        result = integrator._review_snapshot(status_path)
        assert len(result) == 1

    def test_empty_lists(self, tmp_path: Path) -> None:
        """Ordinary empty lists for origin fields should allow ordinary work."""
        row = _make_row("ok-2", depends_on=[], replaced_by=[])
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        result = integrator._review_snapshot(status_path)
        assert len(result) == 1

    def test_from_atlas_false(self, tmp_path: Path) -> None:
        """A genuine bool False for from_atlas should allow ordinary work."""
        row = _make_row("ok-3", from_atlas=False)
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        result = integrator._review_snapshot(status_path)
        assert len(result) == 1

    def test_valid_work_item_string(self, tmp_path: Path) -> None:
        """A valid nonempty ordinary work item string should allow ordinary work."""
        row = _make_row("ok-6", work_item="SCR-1234")
        row["local_review"] = {
            "sha": row["sha"],
            "verdict": "approve",
            "blocks": False,
            "findings": [],
            "probes": 0,
        }
        status_path = tmp_path / "status.json"
        _write_status(status_path, [row])
        result = integrator._review_snapshot(status_path)
        assert len(result) == 1
