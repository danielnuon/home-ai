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


def test_each_nested_boolean_changes_exactly_once() -> None:
    """The inner and outer operators start at column zero and have different replacements."""
    source = "a and b or c"
    variants = mut.mutants("m.py", source, {1})
    assert len(variants) == 2
    assert {(m.before, m.after, m.source) for m in variants} == {
        ("Or", "And", "(a and b) and c"),
        ("And", "Or", "(a or b) or c"),
    }


def test_tied_positions_obey_kind_order_before_cap(monkeypatch) -> None:
    """The first mutation is the comparison even though traversal visits the BoolOp first."""
    monkeypatch.setattr(mut, "MAX_MUTANTS", 1)
    (variant,) = mut.mutants("m.py", "a < b and c", {1})
    assert (variant.kind, variant.before, variant.after, variant.source) == (
        "compare",
        "Lt",
        "GtE",
        "a >= b and c",
    )


def test_docstrings_do_not_hide_other_first_literals() -> None:
    """Module, class and async function strings are special, but the value in return is not."""
    source = """"module"
class A:
    "class"
    async def run(self):
        "async"
        return "body"
"""
    variants = mut.mutants("m.py", source, set(range(1, 7)))
    assert [(m.line, m.kind, m.before) for m in variants] == [
        (6, "return", "return 'body'"),
        (6, "const", "'body'"),
    ]
