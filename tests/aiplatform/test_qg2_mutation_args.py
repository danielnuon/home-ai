"""Tests for mutation_args in scripts/local-coder/gates.py."""

import importlib
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

gates = importlib.import_module("gates")
mutation_args = gates.mutation_args


def _make_diff(paths: list[str]) -> str:
    """Create a diff that adds one line to each *path*."""
    lines = []
    for p in paths:
        lines.append(f"diff --git a/{p} b/{p}")
        lines.append(f"--- a/{p}")
        lines.append(f"+++ b/{p}")
        lines.append("@@ -0,0 +1 @@")
        lines.append(f"+# {p}")
    return "\n".join(lines) + "\n"


def _make_patch(*paths: str) -> str:
    """Create a patch diff changing the given paths."""
    return _make_diff(list(paths))


def test_feature_kind_with_src_py_and_test_files():
    """Kind 'feature', a diff changing src/demo/a.py, allowed paths with test files."""
    patch = _make_patch("src/demo/a.py")
    allowed = ["src/demo/a.py", "tests/demo/test_b.py", "tests/demo/test_a.py"]
    out = "/tmp/mutate.json"
    result = mutation_args("feature", patch, allowed, out)
    expected = [
        "--repo",
        ".",
        "--diff",
        "patch.diff",
        "--tests",
        "python -m pytest -q -x tests/demo/test_a.py tests/demo/test_b.py",
        "--min",
        "0.8",
        "--timeout",
        "120",
        "--out",
        out,
    ]
    assert result == expected


def test_fix_kind_with_src_py_and_test_files():
    """Kind 'fix' works the same."""
    patch = _make_patch("src/demo/a.py")
    allowed = ["src/demo/a.py", "tests/demo/test_b.py", "tests/demo/test_a.py"]
    out = "/tmp/mutate.json"
    result = mutation_args("fix", patch, allowed, out)
    expected = [
        "--repo",
        ".",
        "--diff",
        "patch.diff",
        "--tests",
        "python -m pytest -q -x tests/demo/test_a.py tests/demo/test_b.py",
        "--min",
        "0.8",
        "--timeout",
        "120",
        "--out",
        out,
    ]
    assert result == expected


def test_kind_test_gives_none():
    """Kind 'test' gives None."""
    patch = _make_patch("src/demo/a.py")
    allowed = ["src/demo/a.py", "tests/demo/test_b.py"]
    result = mutation_args("test", patch, allowed, "/tmp/mutate.json")
    assert result is None


def test_kind_docs_gives_none():
    """Kind 'docs' gives None."""
    patch = _make_patch("src/demo/a.py")
    allowed = ["src/demo/a.py", "tests/demo/test_b.py"]
    result = mutation_args("docs", patch, allowed, "/tmp/mutate.json")
    assert result is None


def test_kind_empty_gives_none():
    """Kind '' gives None."""
    patch = _make_patch("src/demo/a.py")
    allowed = ["src/demo/a.py", "tests/demo/test_b.py"]
    result = mutation_args("", patch, allowed, "/tmp/mutate.json")
    assert result is None


def test_docs_only_file_gives_none():
    """A diff that changes only docs/a.md gives None."""
    patch = _make_patch("docs/a.md")
    allowed = ["docs/a.md", "tests/demo/test_b.py"]
    result = mutation_args("feature", patch, allowed, "/tmp/mutate.json")
    assert result is None


def test_py_file_outside_src_and_scripts_gives_none():
    """A diff changing only a .py file outside src/ and scripts/ gives None."""
    patch = _make_patch("lib/demo/a.py")
    allowed = ["lib/demo/a.py", "tests/demo/test_b.py"]
    result = mutation_args("feature", patch, allowed, "/tmp/mutate.json")
    assert result is None


def test_scripts_py_file_qualifies():
    """A diff changing scripts/demo/a.py qualifies."""
    patch = _make_patch("scripts/demo/a.py")
    allowed = ["scripts/demo/a.py", "tests/demo/test_b.py"]
    out = "/tmp/mutate.json"
    result = mutation_args("feature", patch, allowed, out)
    expected = [
        "--repo",
        ".",
        "--diff",
        "patch.diff",
        "--tests",
        "python -m pytest -q -x tests/demo/test_b.py",
        "--min",
        "0.8",
        "--timeout",
        "120",
        "--out",
        out,
    ]
    assert result == expected


def test_no_test_file_in_allowed_paths_gives_none():
    """No test file in allowed_paths gives None."""
    patch = _make_patch("src/demo/a.py")
    allowed = ["src/demo/a.py", "src/demo/b.py"]
    result = mutation_args("feature", patch, allowed, "/tmp/mutate.json")
    assert result is None
