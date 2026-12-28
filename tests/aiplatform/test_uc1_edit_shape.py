"""Contract tests for edit shape validation in change records."""

import json
from pathlib import Path

import pytest

from aiplatform.aivault.changes import (
    MAX_EDITS,
    Change,
    ChangeError,
    Edit,
    save,
)
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault, _make_change

SECRET_SENTINEL = "secret-sentinel"


def _load_change_record(vault: Path, change_id: str) -> dict:
    """Read and parse a change record JSON from disk."""
    folder = vault / layout.SYSTEM / "changes"
    path = folder / f"{change_id}.json"
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _write_change_record(vault: Path, change_id: str, data: dict) -> None:
    """Write a change record JSON to disk."""
    folder = vault / layout.SYSTEM / "changes"
    path = folder / f"{change_id}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def _valid_change(edits: tuple[Edit, ...] | None = None) -> Change:
    """A minimal valid change with one edit."""
    if edits is None:
        edits = (
            Edit(
                rel="notes/hello.md",
                before="old text",
                after=f"new text with {SECRET_SENTINEL}",
            ),
        )
    return _make_change(edits=edits)


class TestEditShapeValidation:
    """Validate every edit before returning a journal record."""

    def test_positive_save_with_one_edit(self, tmp_path: Path) -> None:
        """A valid change with one edit saves without error."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        assert len(record["edits"]) == 1
        assert record["edits"][0]["before"] == "old text"
        assert SECRET_SENTINEL in record["edits"][0]["after"]

    def test_positive_save_with_none_before(self, tmp_path: Path) -> None:
        """A creation edit permits None as before."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            edits=(Edit(rel="notes/new.md", before=None, after=f"content {SECRET_SENTINEL}"),),
        )
        save(vault, change)
        record = _load_change_record(vault, change.id)
        assert record["edits"][0]["before"] is None
        assert SECRET_SENTINEL in record["edits"][0]["after"]

    def test_positive_save_with_none_after(self, tmp_path: Path) -> None:
        """A deletion edit permits None as after."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            edits=(Edit(rel="notes/old.md", before="old content", after=None),),
        )
        save(vault, change)
        record = _load_change_record(vault, change.id)
        assert record["edits"][0]["after"] is None
        assert record["edits"][0]["before"] == "old content"

    @pytest.mark.parametrize(
        "edits",
        [
            pytest.param((), id="empty_edits"),
            pytest.param(
                (
                    Edit(rel="a.md", before="x", after="y"),
                    Edit(rel="b.md", before="p", after="q"),
                ),
                id="multiple_edits",
            ),
        ],
    )
    def test_positive_multiple_valid_edits(self, tmp_path: Path, edits: tuple[Edit, ...]) -> None:
        """Multiple valid edits save without error."""
        vault = _build_vault(tmp_path)
        change = _make_change(edits=edits)
        save(vault, change)

    def test_empty_edits_list(self, tmp_path: Path) -> None:
        """An empty edits list is altered to empty and loads with sentinel error."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = []
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_too_many_edits(self, tmp_path: Path) -> None:
        """MAX_EDITS + 1 edits raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        extra_edits = [
            {"rel": f"note{i}.md", "before": "x", "after": "y"} for i in range(MAX_EDITS + 1)
        ]
        record["edits"] = extra_edits
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_edits_not_a_list(self, tmp_path: Path) -> None:
        """Edits as a dict instead of a list raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = {"rel": "a.md", "before": "x", "after": "y"}
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_bad_later_element_with_good_earlier(self, tmp_path: Path) -> None:
        """A bad edit element beside a good one raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = [
            {"rel": "good.md", "before": "x", "after": "y"},
            {"rel": "bad.md", "before": "x"},
        ]
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_missing_edit_key(self, tmp_path: Path) -> None:
        """An edit missing a required key raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = [{"rel": "a.md", "before": "x"}]
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_extra_edit_key(self, tmp_path: Path) -> None:
        """An edit with an extra key raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = [{"rel": "a.md", "before": "x", "after": "y", "extra": "z"}]
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_numeric_before(self, tmp_path: Path) -> None:
        """A numeric before value raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = [{"rel": "a.md", "before": 42, "after": "y"}]
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_bool_before(self, tmp_path: Path) -> None:
        """A bool before value raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = [{"rel": "a.md", "before": True, "after": "y"}]
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_numeric_after(self, tmp_path: Path) -> None:
        """A numeric after value raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = [{"rel": "a.md", "before": "x", "after": 3.14}]
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_bool_after(self, tmp_path: Path) -> None:
        """A bool after value raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = [{"rel": "a.md", "before": "x", "after": False}]
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_list_valued_rel(self, tmp_path: Path) -> None:
        """A list-valued rel raises ChangeError."""
        vault = _build_vault(tmp_path)
        change = _valid_change()
        save(vault, change)
        record = _load_change_record(vault, change.id)
        record["edits"] = [{"rel": ["a.md"], "before": "x", "after": "y"}]
        _write_change_record(vault, change.id, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            try:
                _load_change_record(vault, change.id)
            except ChangeError as e:
                assert e.__cause__ is None
                raise

    def test_none_before_deletion(self, tmp_path: Path) -> None:
        """A deletion edit with None before is valid."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            edits=(Edit(rel="notes/removed.md", before=None, after="something"),),
        )
        save(vault, change)
        record = _load_change_record(vault, change.id)
        assert record["edits"][0]["before"] is None

    def test_none_after_creation(self, tmp_path: Path) -> None:
        """A creation edit with None after is valid."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            edits=(Edit(rel="notes/new.md", before="something", after=None),),
        )
        save(vault, change)
        record = _load_change_record(vault, change.id)
        assert record["edits"][0]["after"] is None
