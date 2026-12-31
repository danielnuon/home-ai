"""Tests for _probe, _wait, and _found helpers in acceptance.py."""

import os
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from aiplatform.vault import acceptance


class TestProbe:
    """Tests for _probe helper."""

    def test_creates_file_with_exact_text_and_mode(self) -> None:
        """_probe creates a file with the expected text and permissions."""
        old_umask = os.umask(0)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "acceptance.md"
                acceptance._probe(path, "testword")
                assert path.exists()
                assert path.is_file()
                text = path.read_text()
                expected = "---\ntype: note\n---\n\n# Acceptance check\n\ntestword\n"
                assert text == expected
                mode = os.stat(path).st_mode & 0o777
                assert mode == 0o660
        finally:
            os.umask(old_umask)

    def test_existing_file_raises_and_keeps_text(self) -> None:
        """An existing file raises FileExistsError and is not touched."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "acceptance.md"
            path.write_text("original content")
            with pytest.raises(FileExistsError):
                acceptance._probe(path, "testword")
            assert path.read_text() == "original content"

    def test_symlink_raises_and_target_not_made(self) -> None:
        """A symbolic link raises FileExistsError and its target is not created."""
        with tempfile.TemporaryDirectory() as tmp:
            link_path = Path(tmp) / "link.md"
            target_path = Path(tmp) / "target.md"
            link_path.symlink_to(target_path)
            with pytest.raises(FileExistsError):
                acceptance._probe(link_path, "testword")
            assert not target_path.exists()

    def test_fsync_oserror_leaves_no_file(self) -> None:
        """os.fsync raising OSError leaves no file behind."""
        tmp = tempfile.mkdtemp()
        try:
            path = Path(tmp) / "acceptance.md"
            m = patch.object(acceptance.os, "fsync", side_effect=OSError("boom"))
            m.start()
            try:
                with pytest.raises(OSError, match="boom"):
                    acceptance._probe(path, "testword")
                assert not path.exists()
            finally:
                m.stop()
        finally:
            shutil.rmtree(tmp)


class TestWait:
    """Tests for _wait helper."""

    def test_true_at_once_gives_0_with_no_sleep(self) -> None:
        """When ask() is True immediately, returns 0.0 with no sleep."""
        clock_val = [0.0]
        sleep_calls = []

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            sleep_calls.append(n)

        def ask() -> bool:
            return True

        result = acceptance._wait(ask, clock, sleep_func)
        assert result == 0.0
        assert sleep_calls == []

    def test_true_at_clock_2_gives_2(self) -> None:
        """When ask() becomes True at clock 2.0, returns 2.0."""
        clock_val = [0.0]
        sleep_calls = []
        asked = [False]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            sleep_calls.append(n)
            clock_val[0] += n

        def ask() -> bool:
            if not asked[0] and clock_val[0] >= 2.0:
                asked[0] = True
                return True
            return False

        result = acceptance._wait(ask, clock, sleep_func)
        assert result == 2.0

    def test_true_at_exactly_10_gives_10(self) -> None:
        """When ask() becomes True at exactly 10.0, returns 10.0."""
        clock_val = [0.0]
        asked = [False]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            clock_val[0] += n

        def ask() -> bool:
            if not asked[0] and clock_val[0] >= 10.0:
                asked[0] = True
                return True
            return False

        result = acceptance._wait(ask, clock, sleep_func)
        assert result == 10.0

    def test_true_at_10_5_gives_none(self) -> None:
        """When ask() only becomes True at 10.5, returns None."""
        clock_val = [0.0]
        asked = [False]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            clock_val[0] += n

        def ask() -> bool:
            if not asked[0] and clock_val[0] >= 10.5:
                asked[0] = True
                return True
            return False

        result = acceptance._wait(ask, clock, sleep_func)
        assert result is None

    def test_never_true_gives_none_and_ends(self) -> None:
        """When ask() is never True, returns None and stops."""
        clock_val = [0.0]
        sleep_calls = []

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            sleep_calls.append(n)
            clock_val[0] += n

        def ask() -> bool:
            return False

        result = acceptance._wait(ask, clock, sleep_func)
        assert result is None
        # Should have stopped after exceeding SEEN_WITHIN_S
        assert clock_val[0] > acceptance.SEEN_WITHIN_S


class TestFound:
    """Tests for _found helper."""

    def test_own_path_found(self) -> None:
        """_found returns True when the expected rel matches a hit."""
        vault = MagicMock()
        vault.search.return_value = {
            "hits": [
                {"rel": "internal/notes/acceptance-abc123.md"},
            ]
        }
        result = acceptance._found(
            vault, acceptance.DataClass, "iabc123", "internal/notes/acceptance-abc123.md"
        )
        assert result is True

    def test_only_another_path(self) -> None:
        """_found returns False when no hit matches the expected rel."""
        vault = MagicMock()
        vault.search.return_value = {
            "hits": [
                {"rel": "other/notes/something.md"},
            ]
        }
        result = acceptance._found(
            vault, acceptance.DataClass, "iabc123", "internal/notes/acceptance-abc123.md"
        )
        assert result is False

    def test_no_hits(self) -> None:
        """_found returns False when there are no hits."""
        vault = MagicMock()
        vault.search.return_value = {"hits": []}
        result = acceptance._found(
            vault, acceptance.DataClass, "iabc123", "internal/notes/acceptance-abc123.md"
        )
        assert result is False

    def test_no_hits_key(self) -> None:
        """_found returns False when the result has no hits key."""
        vault = MagicMock()
        vault.search.return_value = {}
        result = acceptance._found(
            vault, acceptance.DataClass, "iabc123", "internal/notes/acceptance-abc123.md"
        )
        assert result is False
