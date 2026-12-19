"""Regression tests for nested arithmetic and chained compare mutant ordering.

Verifies the fix for source positions that coincide in nested expressions.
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


def test_nested_arith_mutants():
    """Nested arithmetic 'a + b + c' yields two distinct arith mutants."""
    res = mut.mutants("sample.py", "a + b + c", {1})
    arith = [m for m in res if m.kind == "arith"]
    sources = {m.source for m in arith}
    assert sources == {"a + b - c", "a - b + c"}


def test_chained_compare_kinds():
    """Chained compare '1 < 2 < 3' emits kinds in sorted (line, col, kind) order."""
    res = mut.mutants("sample.py", "1 < 2 < 3", {1})
    kinds = [m.kind for m in res]
    assert kinds == ["compare", "compare", "const", "const", "const"]
