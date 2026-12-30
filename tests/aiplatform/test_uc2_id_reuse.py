"""Refuse every occupied journal id including a symlink."""

import secrets
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import ChangeError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault

NOW = datetime(2026, 12, 30, 12, 0, 0, tzinfo=UTC)
CHG_ID = "chg-20261230-120000-aaaaaa"
EDITS = (journal.Edit(rel="notes/a.md", before=None, after="hello"),)


def _occupy(vault: Path, link_target: str | None = None) -> None:
    """Place a file or symlink at the occupied journal id under _system/changes."""
    system = vault / layout.SYSTEM
    changes_dir = system / journal.FOLDER
    changes_dir.mkdir(parents=True, exist_ok=True)
    path = changes_dir / f"{CHG_ID}.json"
    if link_target is not None:
        path.symlink_to(link_target)
    else:
        path.write_bytes(b"{}")


class TestCommitOccupiedIdRegular:
    """Commit must refuse an occupied journal id that is a regular file."""

    def test_raises_change_error_after_retries(self, tmp_path: Path) -> None:
        """Eight checks (9 draws) then ChangeError, no note written."""
        vault = _build_vault(tmp_path)
        _occupy(vault)

        call_count = [0]

        def fake_token_hex(nbytes: int) -> str:
            call_count[0] += 1
            return "a" * (2 * nbytes)

        with patch.object(secrets, "token_hex", fake_token_hex), pytest.raises(ChangeError):
            journal.commit(
                vault,
                DataClass.INTERNAL,
                EDITS,
                actor="owner",
                kind="note",
                now=NOW,
            )

        # The occupied file must be untouched
        path = vault / layout.SYSTEM / journal.FOLDER / f"{CHG_ID}.json"
        assert path.read_bytes() == b"{}"

        # No new note was created
        notes_dir = vault / layout.CLASS_DIRS[DataClass.INTERNAL] / "notes"
        note_file = notes_dir / "a.md"
        assert not note_file.exists()

    def test_new_draws_recorded(self, tmp_path: Path) -> None:
        """Verify the mock was called for each retry draw."""
        vault = _build_vault(tmp_path)
        _occupy(vault)

        call_count = [0]

        def fake_token_hex(nbytes: int) -> str:
            call_count[0] += 1
            return "a" * (2 * nbytes)

        with patch.object(secrets, "token_hex", fake_token_hex), pytest.raises(ChangeError):
            journal.commit(
                vault,
                DataClass.INTERNAL,
                EDITS,
                actor="owner",
                kind="note",
                now=NOW,
            )

        assert call_count[0] == 9


class TestCommitOccupiedIdSymlink:
    """Commit must refuse an occupied journal id that is a dangling symlink."""

    def test_raises_change_error_after_retries(self, tmp_path: Path) -> None:
        """Eight checks (9 draws) then ChangeError, link untouched, no target created."""
        vault = _build_vault(tmp_path)
        _occupy(vault, link_target=str(tmp_path / "phantom_target"))

        call_count = [0]

        def fake_token_hex(nbytes: int) -> str:
            call_count[0] += 1
            return "a" * (2 * nbytes)

        with patch.object(secrets, "token_hex", fake_token_hex), pytest.raises(ChangeError):
            journal.commit(
                vault,
                DataClass.INTERNAL,
                EDITS,
                actor="owner",
                kind="note",
                now=NOW,
            )

        # The symlink must still exist and point to the same target
        path = vault / layout.SYSTEM / journal.FOLDER / f"{CHG_ID}.json"
        assert path.is_symlink()
        assert path.readlink() == (tmp_path / "phantom_target")

        # No link target was created
        assert not (tmp_path / "phantom_target").exists()

        # No new note was created
        notes_dir = vault / layout.CLASS_DIRS[DataClass.INTERNAL] / "notes"
        note_file = notes_dir / "a.md"
        assert not note_file.exists()

    def test_new_draws_recorded(self, tmp_path: Path) -> None:
        """Verify the mock was called for each retry draw."""
        vault = _build_vault(tmp_path)
        _occupy(vault, link_target=str(tmp_path / "phantom_target"))

        call_count = [0]

        def fake_token_hex(nbytes: int) -> str:
            call_count[0] += 1
            return "a" * (2 * nbytes)

        with patch.object(secrets, "token_hex", fake_token_hex), pytest.raises(ChangeError):
            journal.commit(
                vault,
                DataClass.INTERNAL,
                EDITS,
                actor="owner",
                kind="note",
                now=NOW,
            )

        assert call_count[0] == 9
