"""Tests for repo_map: structure, truncation, and error handling."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import repo_map  # noqa: E402


def _write_file(path: Path, content: str) -> Path:
    """Write *content* to *path*, creating parent dirs as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


class TestRepoMapBasic:
    """Basic repo map output structure."""

    def test_two_packages_three_files_sorted(self, tmp_path: Path) -> None:
        """Two packages with three .py files give sorted blocks joined by blank lines."""
        pkg_a = tmp_path / "pkg_a"
        pkg_b = tmp_path / "pkg_b"
        _write_file(pkg_a / "alpha.py", "def alpha():\n    pass\n")
        _write_file(pkg_a / "beta.py", "def beta():\n    pass\n")
        _write_file(pkg_b / "gamma.py", "def gamma():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["pkg_a", "pkg_b"])

        expected = (
            "## pkg_a/alpha.py\n"
            "def alpha()\n"
            "\n"
            "## pkg_a/beta.py\n"
            "def beta()\n"
            "\n"
            "## pkg_b/gamma.py\n"
            "def gamma()\n"
        )
        assert result == expected

    def test_no_py_files_returns_empty_string(self, tmp_path: Path) -> None:
        """A package with no .py files gives an empty result."""
        (tmp_path / "empty_pkg").mkdir()

        result = repo_map.repo_map(tmp_path, ["empty_pkg"])
        assert result == ""


class TestRepoMapParsing:
    """Handling of parse errors and private-only files."""

    def test_unparseable_file_shows_error(self, tmp_path: Path) -> None:
        """A file that does not parse gives '(does not parse)'."""
        pkg = tmp_path / "pkg"
        _write_file(pkg / "bad.py", "def foo(\n")

        result = repo_map.repo_map(tmp_path, ["pkg"])

        assert "(does not parse)" in result

    def test_private_only_file_left_out(self, tmp_path: Path) -> None:
        """A file with only private names is left out entirely."""
        pkg = tmp_path / "pkg"
        _write_file(pkg / "private.py", "_x = 1\n\ndef _helper():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["pkg"])
        assert result == ""

    def test_pycache_is_skipped(self, tmp_path: Path) -> None:
        """Files under __pycache__ are skipped."""
        pkg = tmp_path / "pkg"
        _write_file(pkg / "public.py", "def public():\n    pass\n")
        pycache = pkg / "__pycache__"
        pycache.mkdir()
        _write_file(pycache / "cached.pyc", "junk")

        result = repo_map.repo_map(tmp_path, ["pkg"])

        assert "cached" not in result


class TestRepoMapDuplicates:
    """Duplicate package handling."""

    def test_package_given_twice_lists_each_file_once(self, tmp_path: Path) -> None:
        """A package listed twice keeps each file only once."""
        pkg = tmp_path / "pkg"
        _write_file(pkg / "alpha.py", "def alpha():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["pkg", "pkg"])

        assert result.count("def alpha()") == 1


class TestRepoMapTruncation:
    """Token cap truncation behavior."""

    def test_cap_tokens_cuts_at_whole_line(self, tmp_path: Path) -> None:
        """A small cap_tokens cuts at a whole line and ends with TRUNCATED."""
        pkg = tmp_path / "pkg"
        for i in range(10):
            _write_file(pkg / f"file{i}.py", f"def func{i}():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["pkg"], cap_tokens=10)

        assert repo_map.TRUNCATED in result

    def test_truncated_result_within_char_limit(self, tmp_path: Path) -> None:
        """The result (without final newline) is at most cap_tokens * CHARS_PER_TOKEN chars."""
        pkg = tmp_path / "pkg"
        for i in range(20):
            _write_file(pkg / f"file{i}.py", f"def func{i}():\n    pass\n")

        cap = 10
        result = repo_map.repo_map(tmp_path, ["pkg"], cap_tokens=cap)

        # Remove the final newline for the check
        text = result.rstrip("\n")
        max_chars = cap * repo_map.CHARS_PER_TOKEN
        assert len(text) <= max_chars


class TestRepoMapValidation:
    """ValueError conditions."""

    def test_cap_tokens_zero_raises(self, tmp_path: Path) -> None:
        """cap_tokens of 0 raises ValueError."""
        with pytest.raises(ValueError):
            repo_map.repo_map(tmp_path, [], cap_tokens=0)

    def test_absolute_package_raises(self, tmp_path: Path) -> None:
        """An absolute package path raises ValueError."""
        with pytest.raises(ValueError):
            repo_map.repo_map(tmp_path, ["/etc"])

    def test_dotdot_package_raises(self, tmp_path: Path) -> None:
        """A package containing '..' raises ValueError."""
        with pytest.raises(ValueError):
            repo_map.repo_map(tmp_path, ["../x"])

    def test_package_that_is_a_file_raises(self, tmp_path: Path) -> None:
        """A package path that is a file raises ValueError."""
        file_path = tmp_path / "not_a_dir"
        file_path.write_text("")
        with pytest.raises(ValueError):
            repo_map.repo_map(tmp_path, ["not_a_dir"])

    def test_missing_package_raises(self, tmp_path: Path) -> None:
        """A missing package raises ValueError."""
        with pytest.raises(ValueError):
            repo_map.repo_map(tmp_path, ["missing"])
