"""Tests for the public repo_map source size limit.

Verifies that repo_map skips files exceeding 1,000,000 bytes while
including files at or below that boundary.
"""

import importlib
import sys
from pathlib import Path

import pytest

# Insert scripts/local-coder into sys.path relative to __file__.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts" / "local-coder"))

repo_map_mod = importlib.import_module("repo_map")


def _make_large_py(path: Path, size: int) -> None:
    """Write a Python file of exactly *size* bytes.

    Uses a very short public function followed by a comment padded
    with ASCII space characters to reach the target size.
    """
    prefix = "def _helper():\n    pass  # "
    comment = "x" * (size - len(prefix.encode("utf-8")))
    path.write_bytes(prefix.encode("utf-8") + comment.encode("utf-8"))


def _make_large_py_with_public_func(path: Path, size: int) -> None:
    """Write a Python file of exactly *size* bytes with a public function.

    Uses the file's stem as the public function name, followed by a comment
    padded with ASCII space characters to reach the target size.
    """
    prefix = f"def {path.stem}():\n    pass  # "
    comment = "x" * (size - len(prefix.encode("utf-8")))
    path.write_bytes(prefix.encode("utf-8") + comment.encode("utf-8"))


MAX_SOURCE = 1_000_000


@pytest.fixture()
def src_package(tmp_path: Path) -> Path:
    """A temporary ``src`` package with three Python files.

    - ``small.py`` – a normal small file.
    - ``at_limit.py`` – exactly 1,000,000 bytes.
    - ``over_limit.py`` – 1,000,001 bytes (one byte over the limit).
    """
    src = tmp_path / "src"
    src.mkdir()
    _make_large_py(src / "small.py", 100)
    _make_large_py(src / "at_limit.py", MAX_SOURCE)
    _make_large_py(src / "over_limit.py", MAX_SOURCE + 1)
    return src


@pytest.fixture()
def src_package_public(tmp_path: Path) -> Path:
    """A temporary ``src`` package with three Python files using public functions.

    - ``small.py`` – a normal small file with public function ``small``.
    - ``at_limit.py`` – exactly 1,000,000 bytes with public function ``at_limit``.
    - ``over_limit.py`` – 1,000,001 bytes with public function ``over_limit``.
    """
    src = tmp_path / "src"
    src.mkdir()
    _make_large_py_with_public_func(src / "small.py", 100)
    _make_large_py_with_public_func(src / "at_limit.py", MAX_SOURCE)
    _make_large_py_with_public_func(src / "over_limit.py", MAX_SOURCE + 1)
    return src


def test_at_limit_file_included(src_package: Path) -> None:
    """A file with exactly 1,000,000 bytes is included in the map."""
    result = repo_map_mod.repo_map(src_package.parent, ["src"])
    assert "## src/at_limit.py" in result


def test_small_file_included(src_package: Path) -> None:
    """A small neighbouring file is included in the map."""
    result = repo_map_mod.repo_map(src_package.parent, ["src"])
    assert "## src/small.py" in result


def test_over_limit_file_excluded(src_package: Path) -> None:
    """A file over 1,000,000 bytes is excluded from the map."""
    result = repo_map_mod.repo_map(src_package.parent, ["src"])
    assert "## src/over_limit.py" not in result


def test_over_limit_header_absent(src_package: Path) -> None:
    """The oversized file header does not appear in the output."""
    result = repo_map_mod.repo_map(src_package.parent, ["src"])
    assert "over_limit" not in result


def test_over_limit_function_absent(src_package: Path) -> None:
    """The oversized file's function signature does not appear in the output."""
    result = repo_map_mod.repo_map(src_package.parent, ["src"])
    assert "_helper" not in result


def test_over_limit_comment_absent(src_package: Path) -> None:
    """The oversized file's comment does not appear in the output."""
    result = repo_map_mod.repo_map(src_package.parent, ["src"])
    # The comment contains 'x' characters; ensure none appear
    assert "xxx" not in result


def test_at_limit_public_function_included(src_package_public: Path) -> None:
    """The at-limit file's public function def appears in the map."""
    result = repo_map_mod.repo_map(src_package_public.parent, ["src"])
    assert "def at_limit(" in result


def test_small_public_function_included(src_package_public: Path) -> None:
    """The small file's public function def appears in the map."""
    result = repo_map_mod.repo_map(src_package_public.parent, ["src"])
    assert "def small(" in result


def test_over_limit_public_function_excluded(src_package_public: Path) -> None:
    """The over-limit file's public function def does not appear in the map."""
    result = repo_map_mod.repo_map(src_package_public.parent, ["src"])
    assert "def over_limit(" not in result
