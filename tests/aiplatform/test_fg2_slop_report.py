"""Tests for scripts/local-coder/slop_gate.report."""

import sys
from pathlib import Path

import pytest

# Ensure the module can be found
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))

import importlib

slop_gate = importlib.import_module("slop_gate")


def test_empty_input() -> None:
    """Empty dict returns empty tuple."""
    assert slop_gate.report({}) == ()


def test_clean_input_no_findings() -> None:
    """Clean Python source with no slop returns empty tuple."""
    source = "x = 1\n"
    assert slop_gate.report({"clean.py": source}) == ()


def test_todo_without_id() -> None:
    """TODO without an issue id is flagged."""
    source = "# TODO fix this\nx = 1\n"
    result = slop_gate.report({"todo.py": source})
    assert result == (("todo.py", 1, "todo-without-id"),)


def test_broad_except() -> None:
    """A broad except clause is flagged."""
    source = "try:\n    pass\nexcept:\n    pass\n"
    result = slop_gate.report({"except.py": source})
    assert result == (("except.py", 3, "broad-except"),)


def test_non_python_path_ignored() -> None:
    """Non-.py paths are silently ignored."""
    source = "# TODO fix this\ndef broken(\n"
    result = slop_gate.report(
        {
            "readme.txt": source,
            "notes.md": source,
            "script.pyc": source,
            "py": source,
        }
    )
    assert result == ()


def test_syntax_error_emits_parse() -> None:
    """A file with syntax error emits (path, 0, 'parse') and continues."""
    bad = "def broken(\n"
    good = "# TODO fix\n"
    result = slop_gate.report({"bad.py": bad, "good.py": good})
    assert ("bad.py", 0, "parse") in result
    assert ("good.py", 1, "todo-without-id") in result


def test_sorted_order() -> None:
    """Files are processed in sorted path order."""
    b_src = "# TODO b\n"
    a_src = "# TODO a\n"
    result = slop_gate.report({"b.py": b_src, "a.py": a_src})
    assert result == (("a.py", 1, "todo-without-id"), ("b.py", 1, "todo-without-id"))


def test_repeats_preserved() -> None:
    """Multiple findings on the same line are all emitted."""
    source = "# TODO fix this\ntry:\n    pass\nexcept:\n    pass\n"
    result = slop_gate.report({"multi.py": source})
    assert result == (
        ("multi.py", 1, "todo-without-id"),
        ("multi.py", 4, "broad-except"),
    )


def test_synthetic_secret_absent_from_output() -> None:
    """A secret in a comment is not included in the output."""
    source = "# SECRET: mypassword123\n# TODO fix\n"
    result = slop_gate.report({"secret.py": source})
    for _path, _line, rule in result:
        assert "mypassword123" not in rule


def test_syntax_error_then_finding_order() -> None:
    """Syntax error file comes before finding file in sorted order."""
    bad = "def broken(\n"
    good = "# TODO fix\n"
    result = slop_gate.report({"a_bad.py": bad, "b_good.py": good})
    assert result[0] == ("a_bad.py", 0, "parse")
    assert result[1] == ("b_good.py", 1, "todo-without-id")


def test_path_with_spaces() -> None:
    """Paths containing spaces are kept intact."""
    source = "# TODO fix\n"
    result = slop_gate.report({"my file.py": source})
    assert result == (("my file.py", 1, "todo-without-id"),)


def test_path_with_colon() -> None:
    """Paths containing colons are kept intact."""
    source = "# TODO fix\n"
    result = slop_gate.report({"a:b.py": source})
    assert result == (("a:b.py", 1, "todo-without-id"),)


def test_unexpected_error_propagated(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unexpected errors from check_source are propagated."""
    monkeypatch.setattr(
        slop_gate,
        "check_source",
        lambda src: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    with pytest.raises(RuntimeError, match="boom"):
        slop_gate.report({"a.py": "x = 1\n"})
