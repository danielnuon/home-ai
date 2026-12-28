"""Tests for recent in the change journal."""

from pathlib import Path
from unittest.mock import patch

from aiplatform.aivault.changes import Change, Edit, load, recent, save
from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_uc1a_read_and_save import _build_vault, _make_change

EDITS = (Edit("notes/hello.md", "old", "new"),)


def test_recent_descending_accessible(tmp_path: Path) -> None:
    """Five records with ids sorted opposite insertion, at least one edit, three classes."""
    vault = _build_vault(tmp_path)
    changes = [
        _make_change(
            cls=DataClass.INTERNAL,
            change_id="chg-20250105-000000-000005",
            edits=EDITS,
        ),
        _make_change(
            cls=DataClass.PUBLIC,
            change_id="chg-20250104-000000-000004",
            edits=EDITS,
        ),
        _make_change(
            cls=DataClass.RESTRICTED,
            change_id="chg-20250103-000000-000003",
            edits=EDITS,
        ),
        _make_change(
            cls=DataClass.PUBLIC,
            change_id="chg-20250102-000000-000002",
            edits=EDITS,
        ),
        _make_change(
            cls=DataClass.PUBLIC,
            change_id="chg-20250101-000000-000001",
            edits=EDITS,
        ),
    ]
    for c in changes:
        save(vault, c)

    result = recent(vault, [DataClass.PUBLIC])
    assert len(result) == 3
    assert result[0].id == "chg-20250104-000000-000004"
    assert result[1].id == "chg-20250102-000000-000002"
    assert result[2].id == "chg-20250101-000000-000001"


def test_recent_limit_two_on_three(tmp_path: Path) -> None:
    """Limit 2 on three allowed records returns exactly two newest."""
    vault = _build_vault(tmp_path)
    for cid in (
        "chg-20250103-000000-000003",
        "chg-20250102-000000-000002",
        "chg-20250101-000000-000001",
    ):
        save(vault, _make_change(cls=DataClass.PUBLIC, change_id=cid, edits=EDITS))

    result = recent(vault, [DataClass.PUBLIC], limit=2)
    assert len(result) == 2
    assert result[0].id == "chg-20250103-000000-000003"
    assert result[1].id == "chg-20250102-000000-000002"


def test_recent_skips_broken_json(tmp_path: Path) -> None:
    """A broken JSON file newer than every good entry is skipped."""
    vault = _build_vault(tmp_path)
    for cid in (
        "chg-20250103-000000-000003",
        "chg-20250102-000000-000002",
        "chg-20250101-000000-000001",
    ):
        save(vault, _make_change(cls=DataClass.PUBLIC, change_id=cid, edits=EDITS))

    folder = vault / "_system" / "changes"
    (folder / "chg-20250104-000000-000004.json").write_text("NOT JSON")

    result = recent(vault, [DataClass.PUBLIC])
    assert len(result) == 3
    assert result[0].id == "chg-20250103-000000-000003"


def test_recent_skips_notes_txt(tmp_path: Path) -> None:
    """A file notes.txt is omitted because it is not .json."""
    vault = _build_vault(tmp_path)
    save(
        vault,
        _make_change(cls=DataClass.PUBLIC, change_id="chg-20250101-000000-000001", edits=EDITS),
    )

    folder = vault / "_system" / "changes"
    (folder / "notes.txt").write_text("hello")

    result = recent(vault, [DataClass.PUBLIC])
    assert len(result) == 1


def test_recent_omits_hidden_class(tmp_path: Path) -> None:
    """A hidden class file is omitted even with a larger limit."""
    vault = _build_vault(tmp_path)
    for cid in (
        "chg-20250103-000000-000003",
        "chg-20250102-000000-000002",
        "chg-20250101-000000-000001",
    ):
        save(vault, _make_change(cls=DataClass.PUBLIC, change_id=cid, edits=EDITS))

    folder = vault / "_system" / "changes"
    (folder / ".hidden.json").write_text('{"version": 1}')

    result = recent(vault, [DataClass.PUBLIC], limit=10)
    assert len(result) == 3


def test_recent_empty_classes(tmp_path: Path) -> None:
    """No permitted classes returns empty."""
    vault = _build_vault(tmp_path)
    save(
        vault,
        _make_change(cls=DataClass.PUBLIC, change_id="chg-20250101-000000-000001", edits=EDITS),
    )

    result = recent(vault, [])
    assert result == []


def test_recent_no_folder(tmp_path: Path) -> None:
    """No folder returns empty."""
    vault = _build_vault(tmp_path)
    result = recent(vault, [DataClass.PUBLIC])
    assert result == []


def test_recent_spy_load_calls(tmp_path: Path) -> None:
    """Five public records, spy on load for limit=2: exactly two calls with newest ids."""
    vault = _build_vault(tmp_path)
    for cid in (
        "chg-20250105-000000-000005",
        "chg-20250104-000000-000004",
        "chg-20250103-000000-000003",
        "chg-20250102-000000-000002",
        "chg-20250101-000000-000001",
    ):
        save(vault, _make_change(cls=DataClass.PUBLIC, change_id=cid, edits=EDITS))

    # Add a genuinely restricted valid record hidden by PUBLIC.
    save(
        vault,
        _make_change(
            cls=DataClass.RESTRICTED,
            change_id="chg-20241231-000000-000006",
            edits=EDITS,
        ),
    )

    call_ids: list[str] = []

    original_load = load

    def spy_load(root: Path, change_id: str) -> Change:
        call_ids.append(change_id)
        return original_load(root, change_id)

    with patch("aiplatform.aivault.changes.load", side_effect=spy_load):
        result = recent(vault, [DataClass.PUBLIC], limit=2)

    assert len(result) == 2
    assert len(call_ids) == 2
    assert call_ids[0] == "chg-20250105-000000-000005"
    assert call_ids[1] == "chg-20250104-000000-000004"
    assert [item.id for item in result] == call_ids


def test_recent_limit_zero_clamps(tmp_path: Path) -> None:
    """Limit 0 clamps to minimum and returns one record."""
    vault = _build_vault(tmp_path)
    for cid in (
        "chg-20250102-000000-000002",
        "chg-20250101-000000-000001",
    ):
        save(vault, _make_change(cls=DataClass.PUBLIC, change_id=cid, edits=EDITS))

    result = recent(vault, [DataClass.PUBLIC], limit=0)
    assert len(result) == 1
    assert result[0].id == "chg-20250102-000000-000002"
