"""Tests for const and return mutant kinds in scripts/local-coder/mutate.py.

Tests for const and return kinds (mu2b scope).
"""

import importlib.util
import sys
from pathlib import Path

import hypothesis
import hypothesis.strategies as st

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def test_return_and_compare_mutants():
    """Test 1: return and compare mutants on line 2."""
    source = "def f(a, b):\n    return a < b\n"
    res = mut.mutants("test.py", source, {2})
    assert len(res) == 2
    # First: return at col 4
    m0 = res[0]
    assert m0.line == 2
    assert m0.col == 4
    assert m0.kind == "return"
    assert m0.before == "return a < b"
    assert m0.after == "return None"
    # Second: compare at col 11
    m1 = res[1]
    assert m1.line == 2
    assert m1.col == 11
    assert m1.kind == "compare"


def test_arith_and_const_mutants():
    """Test 2: arith (a - 1) and const (a + 2) mutants."""
    source = "y = a + 1"
    res = mut.mutants("test.py", source, {1})
    assert len(res) == 2
    # First: arith at col 4
    m0 = res[0]
    assert m0.kind == "arith"
    assert m0.before == "Add"
    assert m0.after == "Sub"
    # Second: const at col 8
    m1 = res[1]
    assert m1.kind == "const"
    assert m1.before == "1"
    assert m1.after == "2"


def test_const_bool():
    """Test 3a: True -> False."""
    source = "flag = True"
    res = mut.mutants("test.py", source, {1})
    assert len(res) == 1
    assert res[0].kind == "const"
    assert res[0].before == "True"
    assert res[0].after == "False"


def test_const_str_nonempty():
    """Test 3b: non-empty str -> empty str."""
    source = 's = "x"'
    res = mut.mutants("test.py", source, {1})
    assert len(res) == 1
    assert res[0].kind == "const"
    assert res[0].before == "'x'"
    assert res[0].after == "''"


def test_const_str_empty():
    """Test 3c: empty str -> 'x'."""
    source = 's = ""'
    res = mut.mutants("test.py", source, {1})
    assert len(res) == 1
    assert res[0].kind == "const"
    assert res[0].before == "''"
    assert res[0].after == "'x'"


def test_no_mutant_for_none():
    """Test 4a: None gives no mutant."""
    source = "n = None"
    res = mut.mutants("test.py", source, {1})
    assert len(res) == 0


def test_no_mutant_for_float():
    """Test 4b: float gives no mutant."""
    source = "f = 1.5"
    res = mut.mutants("test.py", source, {1})
    assert len(res) == 0


def test_docstring_not_mutated():
    """Test 5a: a function docstring is not mutated."""
    source = 'def f():\n    """docstring"""\n    x = 1\n'
    res = mut.mutants("test.py", source, {1, 2, 3})
    const_mutants = [m for m in res if m.kind == "const"]
    # Only the x = 1 should be mutated, not the docstring
    assert len(const_mutants) == 1
    assert const_mutants[0].line == 3


def test_string_in_body_is_mutated():
    """Test 5b: a string assigned in the body is mutated."""
    source = 'def f():\n    """docstring"""\n    s = "hello"\n'
    res = mut.mutants("test.py", source, {1, 2, 3})
    const_mutants = [m for m in res if m.kind == "const"]
    assert len(const_mutants) == 1
    assert const_mutants[0].line == 3


def test_return_none_no_mutant():
    """Test 6a: return None gives no return mutant."""
    source = "def f():\n    return None\n"
    res = mut.mutants("test.py", source, {2})
    return_mutants = [m for m in res if m.kind == "return"]
    assert len(return_mutants) == 0


def test_bare_return_no_mutant():
    """Test 6b: bare return gives no return mutant."""
    source = "def f():\n    return\n"
    res = mut.mutants("test.py", source, {2})
    return_mutants = [m for m in res if m.kind == "return"]
    assert len(return_mutants) == 0


@hypothesis.given(n=st.integers(min_value=0, max_value=10_000))
def test_const_int_property(n):
    """Property test: v = n gives one const mutant whose source executes to v == n + 1."""
    source = f"v = {n}\n"
    res = mut.mutants("p.py", source, {1})
    assert len(res) == 1
    m = res[0]
    assert m.kind == "const"
    # Execute the mutated source and check v == n + 1
    local_vars = {}
    exec(m.source, {}, local_vars)
    assert local_vars["v"] == n + 1
