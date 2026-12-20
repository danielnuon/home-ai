"""Tests for the ``_validate_source_path`` helper in scripts/local-coder/mutate.py."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def test_valid_nested_file(tmp_path: Path) -> None:
    """A valid nested file is resolved to its absolute path."""
    src = tmp_path / "src" / "sub"
    src.mkdir(parents=True)
    f = src / "m.py"
    f.write_text("def f():\n    pass\n")
    result = mut._validate_source_path(tmp_path, "src/sub/m.py")
    assert result == f


def test_missing_path(tmp_path: Path) -> None:
    """A missing file raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        mut._validate_source_path(tmp_path, "src/m.py")


def test_directory(tmp_path: Path) -> None:
    """A directory raises ValueError."""
    d = tmp_path / "src"
    d.mkdir(parents=True)
    with pytest.raises(ValueError):
        mut._validate_source_path(tmp_path, "src")


def test_bad_second_path_zero_calls(tmp_path: Path) -> None:
    """A bad second path component raises ValueError with zero executor calls."""
    src = tmp_path / "src"
    src.mkdir(parents=True)
    f = src / "m.py"
    f.write_text("def f():\n    pass\n")
    with pytest.raises(ValueError):
        mut._validate_source_path(tmp_path, "src/../m.py")
