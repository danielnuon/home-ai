"""Tests for rejecting a stalled write or invalid text before replacing the old journal record."""

import json
import os
from pathlib import Path

import pytest

from aiplatform.aivault.changes import Edit, save
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault, _make_change


class TestStalledWrite:
    """Tests for rejecting a stalled write or invalid text before replacing the old journal record."""

    def test_os_write_returns_zero_then_raises(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """os.write returns zero on first call then raises AssertionError immediately."""
        vault = _build_vault(tmp_path)
        change = _make_change()
        first_call = True

        def stall_write(fd: int, data: bytes) -> int:
            nonlocal first_call
            if first_call:
                first_call = False
                return 0
            raise AssertionError("stalled write retried")

        monkeypatch.setattr(os, "write", stall_write)

        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            try:
                save(vault, change)
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

    def test_invalid_change_id(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """An invalid change id is rejected before replacing the old record."""
        vault = _build_vault(tmp_path)
        # First save a good record to have prior bytes
        good_change = _make_change(change_id="chg-20250101-000000-aaaaaa")
        save(vault, good_change)

        # Now try with an invalid id
        bad_change = _make_change(change_id="bad-id")

        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            try:
                save(vault, bad_change)
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

        # The good record should still be intact
        folder = vault / layout.SYSTEM / "changes"
        files = [f for f in folder.iterdir() if not f.name.startswith(".")]
        assert len(files) == 1
        assert files[0].name == "chg-20250101-000000-aaaaaa.json"
        with open(files[0]) as f:
            obj = json.loads(f.read())
        assert obj["id"] == "chg-20250101-000000-aaaaaa"

    def test_invalid_utf8_text_in_edit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Invalid UTF-8 text via chr(0xD800) as after is rejected without changing prior file."""
        vault = _build_vault(tmp_path)
        # First save a good record to have prior bytes
        good_change = _make_change(
            change_id="chg-20250101-000000-aaaaaa",
            edits=(Edit("notes/test.md", None, "good text"),),
        )
        save(vault, good_change)

        # Try with invalid UTF-8 surrogate character
        bad_change = _make_change(
            change_id="chg-20250102-000000-bbbbbb",
            edits=(Edit("notes/test.md", None, chr(0xD800)),),
        )

        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            try:
                save(vault, bad_change)
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

        # The good record should still be intact
        folder = vault / layout.SYSTEM / "changes"
        files = [f for f in folder.iterdir() if not f.name.startswith(".")]
        assert len(files) == 1
        with open(files[0]) as f:
            obj = json.loads(f.read())
        assert obj["edits"][0]["after"] == "good text"

    def test_short_positive_write_with_non_ascii(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Short positive writes still succeed with non-ASCII."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            change_id="chg-20250101-000000-aaaaaa",
            edits=(Edit("notes/test.md", None, "héllo wörld"),),
        )

        save(vault, change)

        folder = vault / layout.SYSTEM / "changes"
        files = [f for f in folder.iterdir() if not f.name.startswith(".")]
        assert len(files) == 1
        with open(files[0]) as f:
            obj = json.loads(f.read())
        assert obj["id"] == "chg-20250101-000000-aaaaaa"
        assert obj["edits"][0]["after"] == "héllo wörld"

    def test_short_positive_write_with_crlf(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Short positive writes still succeed with CRLF."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            change_id="chg-20250101-000000-aaaaaa",
            edits=(Edit("notes/test.md", None, "line1\r\nline2\r\n"),),
        )

        save(vault, change)

        folder = vault / layout.SYSTEM / "changes"
        files = [f for f in folder.iterdir() if not f.name.startswith(".")]
        assert len(files) == 1
        with open(files[0]) as f:
            obj = json.loads(f.read())
        assert obj["id"] == "chg-20250101-000000-aaaaaa"
        assert obj["edits"][0]["after"] == "line1\r\nline2\r\n"

    def test_no_temp_names_in_error(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The error message contains no temp file names."""
        vault = _build_vault(tmp_path)
        change = _make_change()
        first_call = True

        def stall_write(fd: int, data: bytes) -> int:
            nonlocal first_call
            if first_call:
                first_call = False
                return 0
            raise AssertionError("stalled write retried")

        monkeypatch.setattr(os, "write", stall_write)

        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ) as exc_info:
            try:
                save(vault, change)
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

        assert ".tmp" not in str(exc_info.value)

    def test_preserve_prior_bytes_on_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Prior bytes are preserved when save fails."""
        vault = _build_vault(tmp_path)
        # Save a good record first
        good_change = _make_change(
            change_id="chg-20250101-000000-aaaaaa",
            edits=(Edit("notes/test.md", None, "original"),),
        )
        save(vault, good_change)

        filepath = vault / layout.SYSTEM / "changes" / "chg-20250101-000000-aaaaaa.json"
        prior_bytes = filepath.read_bytes()

        # Try to save a bad change that will stall
        bad_change = _make_change(
            change_id="chg-20250102-000000-bbbbbb",
            edits=(Edit("notes/test.md", None, "sentinel"),),
        )
        first_call = True

        def stall_write(fd: int, data: bytes) -> int:
            nonlocal first_call
            if first_call:
                first_call = False
                return 0
            raise AssertionError("stalled write retried")

        monkeypatch.setattr(os, "write", stall_write)

        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            try:
                save(vault, bad_change)
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

        # Prior bytes should be exactly the same
        assert filepath.read_bytes() == prior_bytes

    def test_nonempty_tuple_with_sentinel(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A nonempty tuple of one Edit("notes/test.md", None, "sentinel") with valid change id."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            change_id="chg-20250101-000000-aaaaaa",
            edits=(Edit("notes/test.md", None, "sentinel"),),
        )

        save(vault, change)

        folder = vault / layout.SYSTEM / "changes"
        files = [f for f in folder.iterdir() if not f.name.startswith(".")]
        assert len(files) == 1
        with open(files[0]) as f:
            obj = json.loads(f.read())
        assert obj["id"] == "chg-20250101-000000-aaaaaa"
        assert obj["edits"][0]["rel"] == "notes/test.md"
        assert obj["edits"][0]["after"] == "sentinel"
