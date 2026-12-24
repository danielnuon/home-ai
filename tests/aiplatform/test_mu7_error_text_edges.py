"""Tests for edge cases in error text mutation skipping.

Tests that real code in raise statements is still mutated.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_error_edges", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def _get_mutants(source: str, lines: set[int] | None = None) -> list[tuple[str, str, str]]:
    """Return [(m.kind, m.before, m.after) for m in mut.mutants("a.py", source, lines)]."""
    if lines is None:
        lines = {1}
    return [(m.kind, m.before, m.after) for m in mut.mutants("a.py", source, lines)]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('raise ValueError("")', []),
        ("raise ValueError(True)", [("const", "True", "False")]),
        ('raise ValueError(f(x, "key"))', [("const", "'key'", "''")]),
        ("raise ValueError(f\"bad {d['k']}\")", [("const", "'k'", "''")]),
        ('raise Bad(code="x")', [("const", "'x'", "''")]),
        ('raise ValueError("bad") from other("cause")', [("const", "'cause'", "''")]),
    ],
)
def test_error_text_edges(source: str, expected: list[tuple[str, str, str]]) -> None:
    """Test that real code in raise statements is still mutated."""
    result = _get_mutants(source)
    assert result == expected


def test_error_text_with_lines() -> None:
    """Test that lines parameter works with multi-line source."""
    source = 'if a == 1:\n    raise ValueError("bad")\n'
    lines = {1, 2}
    result = _get_mutants(source, lines)
    expected = [("compare", "Eq", "NotEq"), ("const", "1", "2")]
    assert result == expected
