"""Tests for repo_map: control-character filenames and cache directories are omitted."""

import importlib
import sys
from pathlib import Path

_LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
if str(_LOCAL_CODER) not in sys.path:
    sys.path.insert(0, str(_LOCAL_CODER))

repo_map = importlib.import_module("repo_map")


def _write_file(path: Path, content: str) -> Path:
    """Write *content* to *path*, creating parent dirs as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


class TestControlCharEntries:
    """Control-character directory and file names must be ignored."""

    def test_newline_directory_is_ignored(self, tmp_path: Path) -> None:
        """A directory whose name contains a newline is skipped."""
        pkg = tmp_path / "src" / "pkg"
        nl_dir = pkg / "dir\nwith\nnewlines"
        nl_dir.mkdir(parents=True)
        _write_file(nl_dir / "mod.py", "def newline_func():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["src"])

        assert "newline_func" not in result

    def test_tab_filename_is_ignored(self, tmp_path: Path) -> None:
        """A file whose name contains a tab is skipped."""
        pkg = tmp_path / "src" / "pkg"
        pkg.mkdir(parents=True)
        _write_file(pkg / "mod\ttab.py", "def tab_func():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["src"])

        assert "tab_func" not in result

    def test_control_char_directory_is_ignored(self, tmp_path: Path) -> None:
        """A directory whose name contains a control character is skipped."""
        pkg = tmp_path / "src" / "pkg"
        ctrl_dir = pkg / "dir\x07with\x08ctrl"
        ctrl_dir.mkdir(parents=True)
        _write_file(ctrl_dir / "mod.py", "def ctrl_func():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["src"])

        assert "ctrl_func" not in result


class TestCacheDirectories:
    """__pycache__ directories must be omitted from traversal."""

    def test_pycache_at_root_is_skipped(self, tmp_path: Path) -> None:
        """A __pycache__ directory at the package root is skipped."""
        pyc = tmp_path / "__pycache__"
        pyc.mkdir()
        _write_file(pyc / "mod.py", "def cached_func():\n    pass\n")

        result = repo_map.repo_map(tmp_path, [])

        assert "cached_func" not in result

    def test_nested_pycache_is_skipped(self, tmp_path: Path) -> None:
        """A __pycache__ directory nested inside a package is skipped."""
        pkg = tmp_path / "src" / "pkg" / "__pycache__"
        pkg.mkdir(parents=True)
        _write_file(pkg / "mod.py", "def nested_cached():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["src"])

        assert "nested_cached" not in result

    def test_hidden_pycache_is_skipped(self, tmp_path: Path) -> None:
        """A __pycache__ inside a hidden directory is skipped."""
        hidden = tmp_path / ".hidden" / "__pycache__"
        hidden.mkdir(parents=True)
        _write_file(hidden / "mod.py", "def hidden_cached():\n    pass\n")

        result = repo_map.repo_map(tmp_path, [])

        assert "hidden_cached" not in result


class TestNonPyFiles:
    """Non-.py files must not contribute to the map."""

    def test_txt_file_is_ignored(self, tmp_path: Path) -> None:
        """A .txt file is skipped."""
        pkg = tmp_path / "src" / "pkg"
        pkg.mkdir(parents=True)
        _write_file(pkg / "mod.txt", "def not_python():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["src"])

        assert "not_python" not in result

    def test_py_bak_extension_ignored(self, tmp_path: Path) -> None:
        """A .py.bak file is skipped."""
        pkg = tmp_path / "src" / "pkg"
        pkg.mkdir(parents=True)
        _write_file(pkg / "mod.py.bak", "def backup_func():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["src"])

        assert "backup_func" not in result


class TestOrdinaryPyFile:
    """Only ordinary .py files should contribute lines."""

    def test_ordinary_py_contributes(self, tmp_path: Path) -> None:
        """An ordinary .py file in a nested package contributes its signatures."""
        pkg = tmp_path / "src" / "mypackage" / "sub"
        pkg.mkdir(parents=True)
        _write_file(pkg / "mod.py", "def public_func():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["src"])

        assert "## src/mypackage/sub/mod.py" in result
        assert "def public_func()" in result

    def test_only_ordinary_py_in_output(self, tmp_path: Path) -> None:
        """Only the ordinary .py file appears; all edge-case files are omitted."""
        pkg = tmp_path / "src" / "mypackage" / "sub"
        pkg.mkdir(parents=True)
        _write_file(pkg / "mod.py", "def public_func():\n    pass\n")
        _write_file(pkg / "mod.txt", "def ignored_txt():\n    pass\n")
        _write_file(pkg / "mod.py.bak", "def ignored_bak():\n    pass\n")
        nl_dir = pkg / "dir\nwith\nnewlines"
        nl_dir.mkdir()
        _write_file(nl_dir / "mod.py", "def ignored_nl():\n    pass\n")
        _write_file(pkg / "mod\ttab.py", "def ignored_tab():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["src"])

        assert "public_func" in result
        assert "ignored_txt" not in result
        assert "ignored_bak" not in result
        assert "ignored_nl" not in result
        assert "ignored_tab" not in result
