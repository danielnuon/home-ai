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


class TestRepoMapTruncation:
    """Truncation tests."""

    def test_truncated_ends_with_truncated_and_newline(self, tmp_path: Path) -> None:
        """A cut map ends with TRUNCATED and one newline, and every line before it is a
        whole line of the uncut map in order.
        """
        pkg = tmp_path / "pkg"
        for i in range(20):
            _write_file(pkg / f"file{i}.py", f"def func{i}():\n    pass\n")

        cap = 40
        result = repo_map.repo_map(tmp_path, ["pkg"], cap_tokens=cap)
        assert result.endswith("\n")

        # The cut map fits the cap
        assert len(result.rstrip("\n")) <= cap * repo_map.CHARS_PER_TOKEN

        lines = result.splitlines()
        assert lines[-1] == repo_map.TRUNCATED

        # With cap=40 some lines are kept, not zero
        assert lines[:-1]

        # The lines before TRUNCATED must be whole lines from the uncut map in order
        uncapped = repo_map.repo_map(tmp_path, ["pkg"])
        uncapped_lines = uncapped.splitlines()

        assert lines[:-1] == uncapped_lines[: len(lines[:-1])]

        for line in lines[:-1]:
            assert line in uncapped_lines

        # Verify order
        uncapped_set = list(uncapped_lines)
        kept = lines[:-1]
        idx = 0
        for k in kept:
            while idx < len(uncapped_set) and uncapped_set[idx] != k:
                idx += 1
            assert idx < len(uncapped_set), f"{k!r} not found in uncapped map"
            idx += 1


class TestRepoMapSignatureFixes:
    """Tests for the review fixes: positional-only args, staticmethod, docstrings,
    non-UTF-8 files, and tight caps.
    """

    def test_posonly_in_function(self) -> None:
        """Positional-only parameters in a function are included."""
        source = "def f(a, /, b):\n    pass\n"
        result = repo_map.signatures(source)
        assert result == ["def f(a, b)"]

    def test_posonly_in_method(self) -> None:
        """Positional-only parameters in a method are included."""
        source = "class C:\n    def f(self, a, /, b):\n        pass\n"
        result = repo_map.signatures(source)
        assert result == ["class C", "    def f(a, b)"]

    def test_staticmethod(self) -> None:
        """A staticmethod includes all its parameters (no self dropped)."""
        source = "class C:\n    @staticmethod\n    def s(a, b):\n        pass\n"
        result = repo_map.signatures(source)
        assert result == ["class C", "    def s(a, b)"]

    def test_empty_docstring(self) -> None:
        """An empty docstring produces no comment after the signature."""
        source = 'def f(a):\n    """\n    """\n    pass\n'
        result = repo_map.signatures(source)
        assert result == ["def f(a)"]

    def test_empty_docstring_two_quotes(self) -> None:
        """A docstring of two quotes with nothing between does not crash."""
        source = 'def f(a):\n    ""\n    pass\n'
        result = repo_map.signatures(source)
        assert result == ["def f(a)"]

    def test_docstring_starting_with_line_break(self) -> None:
        """A docstring starting with a line break produces no comment."""
        source = 'def f(a):\n    """\nFirst line.\n    """\n    pass\n'
        result = repo_map.signatures(source)
        assert result == ["def f(a)"]

    def test_non_utf8_file(self, tmp_path: Path) -> None:
        """A file that is not UTF-8 gives '(does not parse)'."""
        pkg = tmp_path / "pkg"
        pkg.mkdir()
        fpath = pkg / "bad.py"
        fpath.write_bytes(b"\xff\xfe")
        result = repo_map.repo_map(tmp_path, ["pkg"])
        assert result == "## pkg/bad.py\n(does not parse)\n"

    def test_cap_of_one_token(self, tmp_path: Path) -> None:
        """A cap of 1 token still produces at least the TRUNCATED line."""
        pkg = tmp_path / "pkg"
        _write_file(pkg / "a.py", "def a():\n    pass\n")
        _write_file(pkg / "b.py", "def b():\n    pass\n")

        result = repo_map.repo_map(tmp_path, ["pkg"], cap_tokens=1)
        assert result.endswith("\n")
        lines = result.splitlines()
        assert lines[-1] == repo_map.TRUNCATED
