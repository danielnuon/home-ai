"""Tests for the _error_text function in scripts/local-coder/mutate.py.

Tests that error message text is skipped from mutations.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_error_text", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def _get_mutants(source: str) -> list[tuple[str, str, str]]:
    """Return [(m.kind, m.before, m.after) for m in mut.mutants("a.py", source, lines)]."""
    lines = {1}
    return [(m.kind, m.before, m.after) for m in mut.mutants("a.py", source, lines)]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('raise ValueError("bad")', []),
        ('raise ValueError(f"bad {x}: {y}")', []),
        ('raise ValueError("a", "b")', []),
        ("raise ValueError(3)", [("const", "3", "4")]),
        ('x = ValueError("bad")', [("const", "'bad'", "''")]),
    ],
)
def test_error_text_skipped(source: str, expected: list[tuple[str, str, str]]) -> None:
    """Test that error message text is skipped from mutations."""
    result = _get_mutants(source)
    assert result == expected
