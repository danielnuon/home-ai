"""Tests for diffcheck.is_test_file (spec v2 9.3, decision 259)."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "diffcheck.py"
_SPEC = importlib.util.spec_from_file_location("diffcheck_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
dc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dc
_SPEC.loader.exec_module(dc)

is_test_file = dc.is_test_file


class TestIsTestFileTrue:
    """Paths that should be recognised as test files."""

    @pytest.mark.parametrize(
        "path",
        [
            "tests/x.py",
            "tests/a/b.txt",
            "src/test_x.py",
            "scripts/local-coder/test_q.py",
        ],
    )
    def test_true_paths(self, path: str) -> None:
        """Path is a test file."""
        assert is_test_file(path) is True


class TestIsTestFileFalse:
    """Paths that should NOT be recognised as test files."""

    @pytest.mark.parametrize(
        "path",
        [
            "src/contest.py",
            "src/test_x.txt",
            "testsx/a.py",
            "src/a_test.py",
        ],
    )
    def test_false_paths(self, path: str) -> None:
        """Path is not a test file."""
        assert is_test_file(path) is False


class TestIsTestFileEmpty:
    """Edge case: empty string."""

    def test_empty_string(self) -> None:
        """Empty string is not a test file."""
        assert is_test_file("") is False
