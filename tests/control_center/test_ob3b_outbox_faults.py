"""Tests for the four faults in Outbox.request and Outbox._drop."""

import os
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from control_center.backends.errors import ConflictError, RefusedError
from control_center.backends.outbox import Outbox


def _list_files(folder: Path) -> list[str]:
    """Return sorted list of non-hidden file names in folder."""
    return sorted(f for f in os.listdir(folder) if not f.startswith("."))


def _read_file(folder: Path, name: str) -> bytes:
    """Read the bytes of a file in folder."""
    return (folder / name).read_bytes()


class TestBlankText:
    """Text of only spaces or line breaks is refused."""

    def test_spaces_and_tabs_and_newlines_refused(self, tmp_path: Path) -> None:
        """Blank text with only whitespace is refused and nothing is written."""
        ob = Outbox(folder=tmp_path)
        with pytest.raises(RefusedError, match="request text must not be blank"):
            ob.request("abc1", " \n\t")
        assert _list_files(tmp_path) == []


class TestUnencodableText:
    """Text that UTF-8 can't hold raises RefusedError with from None."""

    def test_surrogate_raises_refused(self, tmp_path: Path) -> None:
        """Surrogate text raises RefusedError with __cause__ None."""
        ob = Outbox(folder=tmp_path)
        with pytest.raises(RefusedError, match="request text can't be saved") as exc_info:
            ob.request("abc1", "a\ud800b")
        assert exc_info.value.__cause__ is None
        assert _list_files(tmp_path) == []


class TestPartialWrite:
    """os.write may write only part of the bytes."""

    def test_loop_writes_all_bytes(self, tmp_path: Path) -> None:
        """With os.write limited to 3 bytes, all bytes are written."""
        ob = Outbox(folder=tmp_path)
        text = "hello world \u00e9"
        original_write = os.write

        def limited_write(fd: int, data: bytes) -> int:
            return original_write(fd, data[:3])

        with patch("os.write", limited_write):
            ob.request("abc1", text)

        files = _list_files(tmp_path)
        assert len(files) == 1
        assert _read_file(tmp_path, files[0]) == text.encode()


class TestRenameConflict:
    """os.rename patched to raise OSError: ConflictError, folder is empty."""

    def test_rename_error_cleans_up(self, tmp_path: Path) -> None:
        """Rename failure cleans up temp file and raises ConflictError."""
        ob = Outbox(folder=tmp_path)

        def bad_rename(src: str, dst: str) -> None:
            os.unlink(src)
            raise OSError("conflict")

        with patch("os.rename", bad_rename), pytest.raises(ConflictError):
            ob.request("abc1", "hello")

        assert _list_files(tmp_path) == []


class TestConcurrentRequests:
    """Two threads request the same item. Exactly one succeeds."""

    def test_two_threads_one_succeeds(self, tmp_path: Path) -> None:
        """Two threads request the same item; one succeeds, one raises ConflictError."""
        ob = Outbox(folder=tmp_path)
        barrier = threading.Barrier(2)
        results: list[str | None] = [None, None]
        errors: list[Exception | None] = [None, None]
        fsync_count = {"n": 0}
        real_fsync = os.fsync

        def slow_fsync(fd: int) -> None:
            if fsync_count["n"] == 0:
                fsync_count["n"] = 1
                time.sleep(0.05)
            real_fsync(fd)

        with patch("os.fsync", slow_fsync):

            def worker(idx: int) -> None:
                try:
                    barrier.wait()
                    result = ob.request("abc1", f"thread-{idx}")
                    results[idx] = result
                except (RefusedError, ConflictError) as exc:
                    errors[idx] = exc

            t0 = threading.Thread(target=worker, args=(0,))
            t1 = threading.Thread(target=worker, args=(1,))
            t0.start()
            t1.start()
            t0.join()
            t1.join()

        # Exactly one succeeded
        succeeded = sum(1 for r in results if r is not None)
        assert succeeded == 1

        # The other raised ConflictError with "already waiting"
        failed = [e for e in errors if e is not None]
        assert len(failed) == 1
        assert isinstance(failed[0], ConflictError)
        assert "already waiting" in str(failed[0])

        # The file holds the winner's text
        files = _list_files(tmp_path)
        assert len(files) == 1
        content = _read_file(tmp_path, files[0])
        winner_idx = 0 if results[0] is not None else 1
        assert content == f"thread-{winner_idx}".encode()
