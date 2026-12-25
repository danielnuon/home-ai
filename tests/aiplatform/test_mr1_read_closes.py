"""Tests for list_closes and read_close (queue task mr1-read-closes)."""

import os
from pathlib import Path

import pytest

from aiplatform.operations import finance_closes, finance_ops
from aiplatform.personal.restricted import Caller, open_restricted

OFF = {"stepup.restricted_views": "off"}


def _store(tmp_path: Path, principals: list[tuple[str, str]]) -> Path:
    path = tmp_path / "personal-restricted.db"
    conn = open_restricted(Caller("tools", restricted_scope=True), path)
    for pid, rel in principals:
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
            (pid, pid, rel),
        )
    conn.close()
    return path


def _write_close(folder: Path, month: str, pid: str, text: str) -> Path:
    filename = f"{month}-{pid}.md"
    filepath = folder / filename
    filepath.write_text(text, encoding="utf-8")
    return filepath


class TestListCloses:
    """list_closes returns months for a principal, newest first, capped at MAX_CLOSES."""

    def test_three_months_newest_first(self, tmp_path: Path) -> None:
        """Three months for owner come back newest first."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        _write_close(folder, "2026-01", "me", "jan")
        _write_close(folder, "2026-03", "me", "mar")
        _write_close(folder, "2026-02", "me", "feb")
        result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
        assert result == {"months": ["2026-03", "2026-02", "2026-01"]}

    def test_25_gives_24(self, tmp_path: Path) -> None:
        """25 months give 24."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        for i in range(25):
            year = 2025 + (i // 12)
            month_num = (i % 12) + 1
            month = f"{year}-{month_num:02d}"
            _write_close(folder, month, "me", f"content {i}")
        result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
        assert len(result["months"]) == 24

    def test_no_store(self, tmp_path: Path) -> None:
        """No store gives no months."""
        absent = tmp_path / "none.db"
        result = finance_closes.list_closes("owner", OFF, path=absent)
        assert result == {"months": []}

    def test_principal_not_in_store(self, tmp_path: Path) -> None:
        """Principal not in store gives no months."""
        store = _store(tmp_path, [("mom", "parent")])
        result = finance_closes.list_closes("owner", OFF, path=store)
        assert result == {"months": []}

    def test_missing_folder(self, tmp_path: Path) -> None:
        """Missing folder gives no months."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "nonexistent"
        result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
        assert result == {"months": []}

    def test_unknown_principal_raises(self, tmp_path: Path) -> None:
        """Unknown principal raises FinanceRefusedError."""
        store = _store(tmp_path, [("me", "self")])
        with pytest.raises(finance_ops.FinanceRefusedError, match="Unknown principal"):
            finance_closes.list_closes("unknown", OFF, path=store)

    def test_step_up_needed_raises(self, tmp_path: Path) -> None:
        """Without step-up, raises FinanceStepUpError."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        with pytest.raises(finance_ops.FinanceStepUpError, match="passkey"):
            finance_closes.list_closes("owner", {}, path=store, folder=folder)

    def test_safe_id_refused(self, tmp_path: Path) -> None:
        """A principal id that SAFE_ID refuses gives no months."""
        store = _store(tmp_path, [("me", "self")])
        original_store_principal = finance_ops.store_principal

        def unsafe_store_principal(conn, principal):
            if principal == "owner":
                return "bad id!"
            return original_store_principal(conn, principal)

        with pytest.MonkeyPatch().context() as mp:
            mp.setattr(finance_ops, "store_principal", unsafe_store_principal)
            folder = tmp_path / "monthly"
            folder.mkdir()
            _write_close(folder, "2026-01", "me", "jan")
            result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
            assert result == {"months": []}


class TestReadClose:
    """read_close returns the exact text for a valid month, or None."""

    def test_exact_text(self, tmp_path: Path) -> None:
        """read_close gives the exact text."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        text = "# January close\n\nSome content.\n"
        _write_close(folder, "2026-01", "me", text)
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": text}

    def test_month_not_in_store(self, tmp_path: Path) -> None:
        """Month not in store gives None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}

    def test_no_store(self, tmp_path: Path) -> None:
        """No store gives None."""
        absent = tmp_path / "none.db"
        result = finance_closes.read_close("owner", "2026-01", OFF, path=absent)
        assert result == {"text": None}

    def test_principal_not_in_store(self, tmp_path: Path) -> None:
        """Principal not in store gives None."""
        store = _store(tmp_path, [("mom", "parent")])
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store)
        assert result == {"text": None}

    def test_missing_folder(self, tmp_path: Path) -> None:
        """Missing folder gives None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "nonexistent"
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}

    def test_unknown_principal_raises(self, tmp_path: Path) -> None:
        """Unknown principal raises FinanceRefusedError."""
        store = _store(tmp_path, [("me", "self")])
        with pytest.raises(finance_ops.FinanceRefusedError, match="Unknown principal"):
            finance_closes.read_close("unknown", "2026-01", OFF, path=store)

    def test_step_up_needed_raises(self, tmp_path: Path) -> None:
        """Without step-up, raises FinanceStepUpError."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        with pytest.raises(finance_ops.FinanceStepUpError, match="passkey"):
            finance_closes.read_close("owner", "2026-01", {}, path=store, folder=folder)

    def test_step_up_needed_raises_missing_month(self, tmp_path: Path) -> None:
        """Without step-up, even a non-existent month raises."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        with pytest.raises(finance_ops.FinanceStepUpError, match="passkey"):
            finance_closes.read_close("owner", "2026-99", {}, path=store, folder=folder)

    def test_safe_id_refused(self, tmp_path: Path) -> None:
        """A principal id that SAFE_ID refuses gives None."""
        store = _store(tmp_path, [("me", "self")])
        original_store_principal = finance_ops.store_principal

        def unsafe_store_principal(conn, principal):
            if principal == "owner":
                return "bad id!"
            return original_store_principal(conn, principal)

        with pytest.MonkeyPatch().context() as mp:
            mp.setattr(finance_ops, "store_principal", unsafe_store_principal)
            folder = tmp_path / "monthly"
            folder.mkdir()
            _write_close(folder, "2026-01", "me", "jan")
            result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
            assert result == {"text": None}


class TestCrossPrincipal:
    """Another principal's close never shows for a different principal."""

    def test_mom_file_not_in_owner_list(self, tmp_path: Path) -> None:
        """A file 2026-01-mom.md is not in the owner's list."""
        store = _store(tmp_path, [("me", "self"), ("mom", "parent")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        _write_close(folder, "2026-01", "me", "owner close")
        _write_close(folder, "2026-01", "mom", "mom close")
        result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
        assert result == {"months": ["2026-01"]}

    def test_read_close_other_principal(self, tmp_path: Path) -> None:
        """read_close for owner on mom's file gives None."""
        store = _store(tmp_path, [("me", "self"), ("mom", "parent")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        _write_close(folder, "2026-01", "mom", "mom close")
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}


class TestInvalidMonths:
    """Invalid month strings give None."""

    @pytest.mark.parametrize(
        "month",
        ["2026-13", "2026-1", "../2026-01", "2026-01\n", ""],
    )
    def test_invalid_months(self, tmp_path: Path, month: str) -> None:
        r"""Months 2026-13, 2026-1, ../2026-01, 2026-01\n and "" give None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        result = finance_closes.read_close("owner", month, OFF, path=store, folder=folder)
        assert result == {"text": None}


class TestSpecialFiles:
    """Symlinks, hard links, folders, FIFOs, large files, non-UTF-8 give None."""

    def test_symlink(self, tmp_path: Path) -> None:
        """A symbolic link gives None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        target = tmp_path / "target.md"
        target.write_text("target content", encoding="utf-8")
        link = folder / "2026-01-me.md"
        link.symlink_to(target)
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}

    def test_hard_link(self, tmp_path: Path) -> None:
        """A hard-linked file gives None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        target = tmp_path / "target.md"
        target.write_text("target content", encoding="utf-8")
        link = folder / "2026-01-me.md"
        link.hardlink_to(target)
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}

    def test_folder_with_name(self, tmp_path: Path) -> None:
        """A folder with that name gives None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        subdir = folder / "2026-01-me.md"
        subdir.mkdir()
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}

    def test_fifo(self, tmp_path: Path) -> None:
        """A FIFO (must not hang) gives None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        fifo = folder / "2026-01-me.md"
        os.mkfifo(str(fifo))
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}

    def test_too_large(self, tmp_path: Path) -> None:
        """262,145 bytes gives None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        filepath = folder / "2026-01-me.md"
        filepath.write_bytes(b"x" * (finance_closes.MAX_CLOSE_BYTES + 1))
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}

    def test_non_utf8(self, tmp_path: Path) -> None:
        """Bytes that are not UTF-8 give None."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        filepath = folder / "2026-01-me.md"
        filepath.write_bytes(b"\xff\xfe")
        result = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert result == {"text": None}

    def test_list_closes_excludes_links_and_folders(self, tmp_path: Path) -> None:
        """list_closes leaves out the link and the folder."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        _write_close(folder, "2026-01", "me", "valid")
        target = tmp_path / "target.md"
        target.write_text("target", encoding="utf-8")
        link = folder / "2026-02-me.md"
        link.symlink_to(target)
        subdir = folder / "2026-03-me.md"
        subdir.mkdir()
        result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
        assert result == {"months": ["2026-01"]}

    def test_list_closes_excludes_tmp_files(self, tmp_path: Path) -> None:
        """Names like 2026-01-owner.md.tmp and .2026-01-owner.md.tmp are excluded."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        _write_close(folder, "2026-01", "me", "valid")
        (folder / "2026-02-me.md.tmp").write_text("tmp", encoding="utf-8")
        (folder / ".2026-01-me.md.tmp").write_text("tmp", encoding="utf-8")
        result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
        assert result == {"months": ["2026-01"]}

    def test_list_closes_excludes_symlink(self, tmp_path: Path) -> None:
        """list_closes leaves out the link."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        _write_close(folder, "2026-01", "me", "valid")
        target = tmp_path / "target.md"
        target.write_text("target", encoding="utf-8")
        link = folder / "2026-02-me.md"
        link.symlink_to(target)
        result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
        assert result == {"months": ["2026-01"]}

    def test_list_closes_excludes_folder(self, tmp_path: Path) -> None:
        """list_closes leaves out the folder."""
        store = _store(tmp_path, [("me", "self")])
        folder = tmp_path / "monthly"
        folder.mkdir()
        _write_close(folder, "2026-01", "me", "valid")
        subdir = folder / "2026-02-me.md"
        subdir.mkdir()
        result = finance_closes.list_closes("owner", OFF, path=store, folder=folder)
        assert result == {"months": ["2026-01"]}
