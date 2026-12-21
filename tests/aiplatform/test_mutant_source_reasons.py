"""Tests for the six diagnostic checks in ``_validate_source_path``."""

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


def test_empty_name(tmp_path: Path) -> None:
    """An empty name raises ValueError with the expected message."""
    with pytest.raises(ValueError, match="relative path must not be empty"):
        mut._validate_source_path(tmp_path, "")


def test_absolute_path(tmp_path: Path) -> None:
    """An absolute path under tmp_path raises ValueError with the expected message."""
    f = tmp_path / "m.py"
    f.write_text("def f():\n    pass\n")
    with pytest.raises(ValueError, match="relative path must not be absolute"):
        mut._validate_source_path(tmp_path, str(f))


def test_parent_component(tmp_path: Path) -> None:
    """A parent component raises ValueError with the expected message."""
    src = tmp_path / "src"
    src.mkdir(parents=True)
    f = src / "m.py"
    f.write_text("def f():\n    pass\n")
    with pytest.raises(ValueError, match="relative path must not contain parent components"):
        mut._validate_source_path(tmp_path, "src/../m.py")


def test_symlink_to_regular_file(tmp_path: Path) -> None:
    """A symlink pointing to a regular temporary file raises ValueError."""
    real = tmp_path / "real.py"
    real.write_text("def f():\n    pass\n")
    link = tmp_path / "link.py"
    link.symlink_to(real)
    with pytest.raises(ValueError, match="path component must not be a symlink"):
        mut._validate_source_path(tmp_path, "link.py")


def test_directory_as_target(tmp_path: Path) -> None:
    """A directory as target raises ValueError with the expected message."""
    d = tmp_path / "src"
    d.mkdir(parents=True)
    with pytest.raises(ValueError, match="path must be a regular file"):
        mut._validate_source_path(tmp_path, "src")


def test_hard_linked_file(tmp_path: Path) -> None:
    """A real hard-linked file raises ValueError with the expected message."""
    f = tmp_path / "original.py"
    f.write_text("def f():\n    pass\n")
    h = tmp_path / "hardlink.py"
    h.hardlink_to(f)
    with pytest.raises(ValueError, match="file must have exactly one hard link"):
        mut._validate_source_path(tmp_path, "hardlink.py")


def test_valid_nested_file(tmp_path: Path) -> None:
    """An ordinary source nested inside a subdirectory is accepted."""
    src = tmp_path / "src" / "sub"
    src.mkdir(parents=True)
    f = src / "m.py"
    f.write_text("def f():\n    pass\n")
    result = mut._validate_source_path(tmp_path, "src/sub/m.py")
    assert result == f
