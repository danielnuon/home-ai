"""Tests for the mutants function in scripts/local-coder/mutate.py.

Tests for compare, bool, and arith kinds only (mu2 scope).
"""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def test_compare_mutant():
    """One compare mutant at line 2, col 11, before==Lt, after==GtE, source contains a >= b."""
    source = "def f(a, b):\n    return a < b\n"
    res = mut.mutants("test.py", source, {2})
    filtered = [m for m in res if m.kind in ("compare", "bool", "arith")]
    assert len(filtered) == 1
    m = filtered[0]
    assert m.line == 2
    assert m.col == 11
    assert m.before == "Lt"
    assert m.after == "GtE"
    assert "a >= b" in m.source


def test_bool_mutant():
    """One bool mutant, source contains a or b."""
    source = "x = a and b"
    res = mut.mutants("test.py", source, {1})
    filtered = [m for m in res if m.kind in ("compare", "bool", "arith")]
    assert len(filtered) == 1
    m = filtered[0]
    assert m.kind == "bool"
    assert "a or b" in m.source


def test_arith_mutant():
    """One arith mutant, Add -> Sub, source contains a - b."""
    source = "y = a + b"
    res = mut.mutants("test.py", source, {1})
    filtered = [m for m in res if m.kind in ("compare", "bool", "arith")]
    assert len(filtered) == 1
    m = filtered[0]
    assert m.kind == "arith"
    assert m.before == "Add"
    assert m.after == "Sub"
    assert "a - b" in m.source


def test_no_arith_for_mod():
    """No operator mutants for Mod (not in ARITH_SWAPS)."""
    source = "z = a % b"
    res = mut.mutants("test.py", source, {1})
    filtered = [m for m in res if m.kind in ("compare", "bool", "arith")]
    assert len(filtered) == 0


def test_chained_compare():
    """Two compare mutants, each changing exactly one operator."""
    source = "a < b < c"
    res = mut.mutants("test.py", source, {1})
    filtered = [m for m in res if m.kind in ("compare", "bool", "arith")]
    assert len(filtered) == 2
    # Each mutant changes exactly one operator
    assert "a >= b < c" in filtered[0].source or "a < b >= c" in filtered[0].source
    assert "a >= b < c" in filtered[1].source or "a < b >= c" in filtered[1].source
    # The two sources should be different
    assert filtered[0].source != filtered[1].source


def test_line_filtering():
    """Only lines in lines are mutated."""
    source = "x = a < b\ny = c < d\n"
    res1 = mut.mutants("test.py", source, {1})
    filtered1 = [m for m in res1 if m.kind in ("compare", "bool", "arith")]
    assert len(filtered1) == 1
    assert filtered1[0].line == 1

    res2 = mut.mutants("test.py", source, {2})
    filtered2 = [m for m in res2 if m.kind in ("compare", "bool", "arith")]
    assert len(filtered2) == 1
    assert filtered2[0].line == 2


def test_unparseable_source():
    """Unparseable source gives []."""
    res = mut.mutants("test.py", "def (", {1})
    assert res == []


def test_max_mutants_cap():
    """300 lines with all lines given: exactly MAX_MUTANTS mutants, sorted by line."""
    lines = set(range(1, 301))
    source = "\n".join(f"x{i} = a{i} < b{i}" for i in range(300))
    res = mut.mutants("test.py", source, lines)
    assert len(res) == mut.MAX_MUTANTS
    # Check sorted by line
    lines_list = [m.line for m in res]
    assert lines_list == sorted(lines_list)


def test_path_copied():
    """Path is copied into every mutant."""
    source = "def f(a, b):\n    return a < b\n"
    res = mut.mutants("my/path.py", source, {2})
    filtered = [m for m in res if m.kind in ("compare", "bool", "arith")]
    assert all(m.path == "my/path.py" for m in filtered)
