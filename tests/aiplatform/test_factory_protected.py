"""Tests for load_patterns and protected_hits in diffcheck."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "diffcheck.py"
_SPEC = importlib.util.spec_from_file_location("diffcheck_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
dc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dc
_SPEC.loader.exec_module(dc)

load_patterns = dc.load_patterns
protected_hits = dc.protected_hits


def test_load_patterns_basic():
    """Test 1: basic parsing with comments, blanks, trailing spaces, duplicates."""
    text = "# c\n\nsrc/aiplatform/approval_gate/\n  .github/  \nMakefile\nMakefile\n"
    result = load_patterns(text)
    assert result == ["src/aiplatform/approval_gate/", ".github/", "Makefile"]


def test_load_patterns_refused_slash():
    """Test 2a: pattern starting with / raises ValueError."""
    try:
        load_patterns("/etc/x")
        raise AssertionError("should have raised")
    except ValueError as e:
        assert "line 1" in str(e)


def test_load_patterns_refused_dotdot():
    """Test 2b: pattern containing .. raises ValueError."""
    try:
        load_patterns("a/../b")
        raise AssertionError("should have raised")
    except ValueError as e:
        assert "line 1" in str(e)


def test_load_patterns_refused_backslash():
    """Test 2c: pattern containing backslash raises ValueError."""
    try:
        load_patterns("a\\b")
        raise AssertionError("should have raised")
    except ValueError as e:
        assert "line 1" in str(e)


def test_load_patterns_refused_star():
    """Test 2d: pattern '*' raises ValueError."""
    try:
        load_patterns("*")
        raise AssertionError("should have raised")
    except ValueError as e:
        assert "line 1" in str(e)


def test_load_patterns_refused_doublestar():
    """Test 2e: pattern '**' raises ValueError."""
    try:
        load_patterns("**")
        raise AssertionError("should have raised")
    except ValueError as e:
        assert "line 1" in str(e)


def test_protected_hits_prefix():
    """Test 3: prefix pattern covers paths starting with it."""
    result = protected_hits(
        ["src/aiplatform/approval_gate/x.py", "src/b.py"],
        ["src/aiplatform/approval_gate/"],
    )
    assert result == ["src/aiplatform/approval_gate/x.py"]


def test_protected_hits_exact():
    """Test 4: exact pattern covers only exact match."""
    result = protected_hits(
        ["Makefile", "Makefile.local", "sub/Makefile"],
        ["Makefile"],
    )
    assert result == ["Makefile"]


def test_protected_hits_wildcard():
    """Test 5: wildcard pattern matches."""
    result = protected_hits(
        ["tests/aiplatform/test_phase11_interfaces.py"],
        ["tests/aiplatform/test_*_interfaces.py"],
    )
    assert result == ["tests/aiplatform/test_phase11_interfaces.py"]


def test_protected_hits_case_insensitive():
    """Test 6: matching is case-insensitive."""
    result = protected_hits(
        ["personas/a.md", ".github/ci.yml"],
        ["Personas/", ".GitHub/"],
    )
    assert result == [".github/ci.yml", "personas/a.md"]


def test_protected_hits_sorted_no_dups():
    """Test 7: output is sorted with duplicates removed."""
    result = protected_hits(
        ["b.py", "a.py", "b.py"],
        ["a.py", "b.py"],
    )
    assert result == ["a.py", "b.py"]


def test_protected_hits_empty():
    """Test 7: no patterns gives []."""
    result = protected_hits(["a.py"], [])
    assert result == []


def test_protected_hits_iterable_once():
    """Regression: one-shot iterable for patterns works for every path."""
    result = protected_hits(
        ["scripts/a.py", "scripts/b.py"],
        iter(["scripts/"]),
    )
    assert result == ["scripts/a.py", "scripts/b.py"]


def test_exact_match_including_glob_characters() -> None:
    """A literal equal path remains covered even when brackets form a glob."""
    paths = iter(["src/[x].py", "src/X.py", "src/y.py"])
    assert protected_hits(paths, iter(["SRC/[x].py"])) == ["src/X.py", "src/[x].py"]


def test_refused_pattern_keeps_original_line_number() -> None:
    """Blank lines, duplicates and comments do not change error locations."""
    import pytest

    with pytest.raises(ValueError, match=r"^line 5: refused pattern '\.\.'$"):
        load_patterns("files/\n# note\n\nfiles/\n  ..  \n")
