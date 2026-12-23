"""Tests for qg3 gate fixes in scripts/local-coder/gates.py."""

import importlib
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

gates = importlib.import_module("gates")
gate_problems = gates.gate_problems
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


def diff_changing_only(path: str) -> str:
    """Create a diff that changes only *path*."""
    return _make_diff([path])


def test_refused_pattern_raises_for_r2() -> None:
    """gate_problems with a refused pattern raises ValueError for R2."""
    patch = _make_diff(["src/demo/a.py"])
    with pytest.raises(ValueError):
        gate_problems(patch, "R2", "../escape\n")


def test_refused_pattern_raises_for_r1() -> None:
    """gate_problems with a refused pattern raises ValueError for R1."""
    patch = _make_diff(["src/demo/a.py"])
    with pytest.raises(ValueError):
        gate_problems(patch, "R1", "../escape\n")


def test_r2_returns_empty_for_protected_file() -> None:
    """gate_problems with R2 and touching protected file returns []."""
    patch = _make_diff(["config/factory/something.py"])
    result = gate_problems(patch, "R2", "config/factory/\n")
    assert result == []


def test_mutation_args_no_py_in_src_scripts() -> None:
    """mutation_args with only a .md file under src/ gives None."""
    patch = diff_changing_only("src/aiplatform/notes.md")
    result = mutation_args("feature", patch, ["tests/aiplatform/test_x.py"], "out.json")
    assert result is None


def test_mutation_args_py_in_src() -> None:
    """mutation_args with a .py file under src/ returns a list."""
    patch = diff_changing_only("src/aiplatform/x.py")
    result = mutation_args("feature", patch, ["tests/aiplatform/test_x.py"], "out.json")
    assert result is not None
    assert isinstance(result, list)


def test_mutation_args_py_outside_src_scripts() -> None:
    """mutation_args with a .py file outside src/ and scripts/ gives None."""
    patch = diff_changing_only("docs/x.py")
    result = mutation_args("feature", patch, ["tests/aiplatform/test_x.py"], "out.json")
    assert result is None
