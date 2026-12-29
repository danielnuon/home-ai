"""Tests for load in the change journal."""

import json
from pathlib import Path

import pytest

from aiplatform.aivault.changes import FOLDER, ChangeError, load
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _write_record(vault: Path, record: dict) -> None:
    """Write a change record JSON file to disk."""
    changes_dir = vault / "_system" / FOLDER
    changes_dir.mkdir(exist_ok=True)
    change_id = record["id"]
    (changes_dir / f"{change_id}.json").write_text(json.dumps(record))


def _valid_record(change_id: str = "chg-20250101-000000-aaaaaa") -> dict:
    """Return a valid change record dict."""
    return {
        "version": 1,
        "id": change_id,
        "at": "2025-01-01T00:00:00+00:00",
        "actor": "owner",
        "kind": "edit",
        "cls": "public",
        "edits": [{"rel": "notes/test.md", "before": None, "after": "sentinel"}],
        "action": "",
        "undoes": "",
        "state": "started",
    }


class TestInvalidVersion:
    """Tests for invalid version fields."""

    def test_version_true(self, tmp_path: Path) -> None:
        """version=True raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["version"] = True
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)

    def test_version_float(self, tmp_path: Path) -> None:
        """version=1.0 raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["version"] = 1.0
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)

    def test_version_2(self, tmp_path: Path) -> None:
        """version=2 raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["version"] = 2
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)

    def test_version_string(self, tmp_path: Path) -> None:
        """version='1' raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["version"] = "1"
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)


class TestInvalidDate:
    """Tests for invalid date fields."""

    def test_at_no_utc(self, tmp_path: Path) -> None:
        """at without UTC timestamp raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["at"] = "2025-01-01T00:00:00"
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)

    def test_at_malformed_date(self, tmp_path: Path) -> None:
        """at with malformed date raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["at"] = "not-a-date"
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)

    def test_at_bool(self, tmp_path: Path) -> None:
        """at as bool raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["at"] = True
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)

    def test_at_null(self, tmp_path: Path) -> None:
        """at as null raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["at"] = None
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)


class TestMalformedId:
    """Tests for malformed change id fields."""

    def test_id_bad_format(self, tmp_path: Path) -> None:
        """id with bad format raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        good_id = record["id"]
        record["id"] = "bad-id"
        folder = vault / "_system" / FOLDER
        folder.mkdir(exist_ok=True)
        (folder / f"{good_id}.json").write_text(json.dumps(record))
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, good_id)
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)
        with pytest.raises(ChangeError, match=r"That change isn't recorded\.$"):
            load(vault, "bad-id")


class TestMalformedAction:
    """Tests for malformed action fields."""

    def test_action_list(self, tmp_path: Path) -> None:
        """action as list raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["action"] = ["a-1"]
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)

    def test_action_bad_format(self, tmp_path: Path) -> None:
        """action with bad format raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["action"] = "Bad-Action"
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)


class TestMalformedUndoes:
    """Tests for malformed undoes fields."""

    def test_undoes_bad_format(self, tmp_path: Path) -> None:
        """undoes with bad format raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["undoes"] = "bad-undoes"
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)


class TestNullKind:
    """Tests for null kind field."""

    def test_kind_null(self, tmp_path: Path) -> None:
        """kind=null raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["kind"] = None
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)


class TestEditsMissingOrEmpty:
    """Tests for missing or empty edits fields."""

    def test_edits_missing(self, tmp_path: Path) -> None:
        """edits missing raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        del record["edits"]
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)

    def test_edits_empty(self, tmp_path: Path) -> None:
        """edits empty raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["edits"] = []
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)


class TestDuplicateEditKeys:
    """Tests for duplicate keys in edit objects."""

    def test_duplicate_before_keys(self, tmp_path: Path) -> None:
        """Duplicate 'before' keys in an edit raises ChangeError with no sentinel and __cause__ None."""
        vault = _build_vault(tmp_path)
        # Syntactically valid JSON with duplicate keys that decodes normally
        # but must be refused by load
        record = {
            "version": 1,
            "id": "chg-20250101-000000-aaaaaa",
            "at": "2025-01-01T00:00:00+00:00",
            "actor": "owner",
            "kind": "edit",
            "cls": "public",
            "edits": [
                '{"rel": "notes/test.md", "before": "first", "before": "second", "after": "sentinel"}'
            ],
            "action": "",
            "undoes": "",
            "state": "started",
        }
        _write_record(vault, record)
        with pytest.raises(ChangeError, match=r"That change's record can't be read\.$") as exc_info:
            try:
                load(vault, record["id"])
            except ChangeError as exc:
                assert exc.__cause__ is None
                raise
        assert isinstance(exc_info.value, ChangeError)


class TestPositiveControl:
    """Positive control tests for valid records."""

    def test_action_and_undoes_roundtrip(self, tmp_path: Path) -> None:
        """action='a-1' and undoes a different valid change id round trips."""
        vault = _build_vault(tmp_path)
        record = _valid_record()
        record["action"] = "a-1"
        record["undoes"] = "chg-20250102-000000-bbbbbb"
        _write_record(vault, record)
        result = load(vault, record["id"])
        assert result.id == record["id"]
        assert result.action == "a-1"
        assert result.undoes == "chg-20250102-000000-bbbbbb"
