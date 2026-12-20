"""Regression tests for mutant write failure and restoration in mutate.py."""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def _make_repo(tmp_path: Path) -> Path:
    """Create a repo with m.py containing a simple function."""
    m = tmp_path / "m.py"
    m.write_text("def f(a):\n    return a + 1\n")
    return tmp_path


def _build_mutants(repo: Path) -> list[mut.Mutant]:
    """Build mutants for m.py in the given repo."""
    source = (repo / "m.py").read_text()
    lines = {2}  # line 2 is `return a + 1`
    return mut.mutants("m.py", source, lines)


def test_write_failure_restores_original(tmp_path: Path) -> None:
    """Test: write_bytes raises OSError and original bytes are restored exactly."""
    repo = _make_repo(tmp_path)
    original = (repo / "m.py").read_bytes()
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "pass"]

    call_count = 0
    _original_write_bytes = Path.write_bytes

    def failing_write(self, data: bytes) -> int:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # First call: write truncated bytes then raise OSError
            truncated = data[: len(data) // 2]
            _original_write_bytes(self, truncated)
            raise OSError("partial write failure")
        # Second call (restoration): succeed
        return _original_write_bytes(self, data)

    with (
        patch("pathlib.Path.write_bytes", failing_write),
        pytest.raises(OSError, match="partial write failure"),
    ):
        mut.run(repo, mutants, cmd, timeout_s=30)

    # Truncated bytes existed at failure time, then original bytes restored
    assert (repo / "m.py").read_bytes() == original


def test_write_failure_no_subprocess_started(tmp_path: Path) -> None:
    """Test: when write_bytes fails, no subprocess is started."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "pass"]

    call_count = 0
    _original_write_bytes = Path.write_bytes

    def failing_write(self, data: bytes) -> int:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # First call: write truncated bytes then raise OSError
            truncated = data[: len(data) // 2]
            _original_write_bytes(self, truncated)
            raise OSError("write failed")
        # Second call (restoration): succeed
        return _original_write_bytes(self, data)

    with (
        patch("pathlib.Path.write_bytes", failing_write),
        patch("subprocess.run") as mock_run,
        pytest.raises(OSError, match="write failed"),
    ):
        mut.run(repo, mutants, cmd, timeout_s=30)

    # No subprocess should have been started (only 2 write_bytes calls:
    # one failed mutant write + one restore)
    assert call_count == 2
    mock_run.assert_not_called()
