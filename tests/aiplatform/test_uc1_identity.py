"""Synthetic contract tests for round-trip vault journal records and rejection of unknown ids."""

import re
from pathlib import Path

import pytest

from aiplatform.aivault.changes import CHANGE_ID, ChangeError, Edit, load, save
from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_uc1a_read_and_save import _build_vault, _make_change


class TestRoundTrip:
    """save then load gives the exact original Change."""

    @pytest.mark.parametrize("cls", DataClass)
    @pytest.mark.parametrize("state", ("started", "done", "undone"))
    def test_round_trip(self, tmp_path: Path, cls: DataClass, state: str) -> None:
        """A valid change in every state and data class round-trips unchanged."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            cls=cls,
            state=state,
            edits=(Edit(rel="notes/hello.md", before=None, after="hello"),),
        )
        save(vault, change)
        loaded = load(vault, change.id)
        assert loaded == change

    def test_move_edit_pair(self, tmp_path: Path) -> None:
        """A move represented as two edits round-trips unchanged."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            cls=DataClass.PUBLIC,
            edits=(
                Edit(rel="notes/old.md", before="old text", after=None),
                Edit(rel="notes/new.md", before=None, after="new text"),
            ),
        )
        save(vault, change)
        loaded = load(vault, change.id)
        assert loaded == change


class TestInvalidIds:
    """load rejects unknown or malformed ids with ChangeError."""

    @pytest.mark.parametrize(
        "change_id",
        ("../x", "chg-1", "", "chg-20250101-000000-aaaaaa\n"),
    )
    def test_invalid_id_raises(self, tmp_path: Path, change_id: str) -> None:
        """An invalid id raises ChangeError with the fixed message."""
        vault = _build_vault(tmp_path)
        with pytest.raises(ChangeError) as exc_info:
            load(vault, change_id)
        assert str(exc_info.value) == "That change isn't recorded."
        assert exc_info.value.__cause__ is None

    def test_valid_nonexistent_id_raises(self, tmp_path: Path) -> None:
        """A valid but nonexistent id raises ChangeError with the fixed message."""
        vault = _build_vault(tmp_path)
        change_id = "chg-20250101-000000-bbbbbb"
        assert re.fullmatch(CHANGE_ID, change_id) is not None
        with pytest.raises(ChangeError) as exc_info:
            load(vault, change_id)
        assert str(exc_info.value) == "That change isn't recorded."
        assert exc_info.value.__cause__ is None
