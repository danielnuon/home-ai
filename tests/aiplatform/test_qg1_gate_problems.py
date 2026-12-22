"""Tests for gate_problems in scripts/local-coder/gates.py."""

import importlib
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

gates = importlib.import_module("gates")
gate_problems = gates.gate_problems


def _add_line(path: str, line: str) -> str:
    """Create a diff that adds one line to *path*."""
    return (
        f"diff --git a/{path} b/{path}\n"
        f"--- a/{path}\n"
        f"+++ b/{path}\n"
        f"@@ -1,1 +1,2 @@\n"
        f"old line\n"
        f"+{line}\n"
    )


def _touch(path: str, line: str) -> str:
    """Create a diff that modifies one line in *path*."""
    return (
        f"diff --git a/{path} b/{path}\n"
        f"--- a/{path}\n"
        f"+++ b/{path}\n"
        f"@@ -1,1 +1,1 @@\n"
        f"-old line\n"
        f"+{line}\n"
    )


def _create(path: str, line: str) -> str:
    """Create a diff that creates *path*."""
    return f"diff --git a/{path} b/{path}\n--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,1 @@\n+{line}\n"


def _remove_test(path: str) -> str:
    """Create a diff that removes a test function from *path*."""
    return (
        f"diff --git a/{path} b/{path}\n"
        f"--- a/{path}\n"
        f"+++ b/{path}\n"
        f"@@ -1,3 +1,1 @@\n"
        f"-def test_x():\n"
        f"-    pass\n"
        f" def test_y():\n"
    )


PROTECTED_TEXT = "scripts/local-coder/\n"


class TestProtectedPaths:
    """Tests for protected-path detection."""

    def test_adding_line_to_non_protected_path(self) -> None:
        """A diff adding one line to src/demo/a.py with patterns 'scripts/local-coder/' gives []."""
        patch = _add_line("src/demo/a.py", "new line")
        result = gate_problems(patch, "R1", PROTECTED_TEXT)
        assert result == []

    def test_touching_protected_file(self) -> None:
        """Protected path detection for a single file.

        A diff touching scripts/local-coder/run.py gives
        ['touches protected paths: scripts/local-coder/run.py'].

        """
        patch = _touch("scripts/local-coder/run.py", "new line")
        result = gate_problems(patch, "R1", PROTECTED_TEXT)
        assert result == ["touches protected paths: scripts/local-coder/run.py"]

    def test_two_protected_files(self) -> None:
        """Two protected files give one problem listing both, sorted, joined by ', '."""
        patch = _touch("scripts/local-coder/run.py", "new line") + _touch(
            "scripts/local-coder/gates.py", "new line"
        )
        result = gate_problems(patch, "R1", PROTECTED_TEXT)
        assert result == [
            "touches protected paths: scripts/local-coder/gates.py, scripts/local-coder/run.py"
        ]

    def test_creating_protected_file(self) -> None:
        """A diff creating scripts/local-coder/new.py (old side /dev/null) counts as protected."""
        patch = _create("scripts/local-coder/new.py", "new line")
        result = gate_problems(patch, "R1", PROTECTED_TEXT)
        assert result == ["touches protected paths: scripts/local-coder/new.py"]


class TestWeakenedTests:
    """Tests for test-weakening detection."""

    def test_removing_test_function(self) -> None:
        """Test weakening detection for a removed test.

        A diff removing a def test_x function from tests/demo/test_a.py gives
        a problem starting 'weakens tests: '.

        """
        patch = _remove_test("tests/demo/test_a.py")
        result = gate_problems(patch, "R1", PROTECTED_TEXT)
        assert result[0].startswith("weakens tests: ")

    def test_r2_skips_protection_and_weakening(self) -> None:
        """With risk 'R2', the protected diff and the weakening diff give []."""
        patch = _touch("scripts/local-coder/run.py", "new line") + _remove_test(
            "tests/demo/test_a.py"
        )
        result = gate_problems(patch, "R2", PROTECTED_TEXT)
        assert result == []

    def test_r9_behaves_like_r1(self) -> None:
        """A risk of 'R9' behaves like R1."""
        patch = _touch("scripts/local-coder/run.py", "new line")
        result = gate_problems(patch, "R9", PROTECTED_TEXT)
        assert result == ["touches protected paths: scripts/local-coder/run.py"]

    def test_weakening_before_protected(self) -> None:
        """Weakening problems come before the protected-path problem when both apply."""
        patch = _touch("scripts/local-coder/run.py", "new line") + _remove_test(
            "tests/demo/test_a.py"
        )
        result = gate_problems(patch, "R1", PROTECTED_TEXT)
        assert result[0].startswith("weakens tests: ")
        assert result[1].startswith("touches protected paths: ")


class TestProtectedTextValidation:
    """Tests for protected_text validation."""

    def test_refused_pattern_raises_value_error(self) -> None:
        r"""protected_text '/etc\n' raises ValueError."""
        patch = _add_line("src/demo/a.py", "new line")
        with pytest.raises(ValueError):
            gate_problems(patch, "R1", "/etc\n")

    def test_comments_and_blanks_ignored(self) -> None:
        """Comment and blank lines in protected_text are ignored."""
        protected_text = "# this is a comment\n\nscripts/local-coder/\n\n# another comment\n"
        patch = _touch("scripts/local-coder/run.py", "new line")
        result = gate_problems(patch, "R1", protected_text)
        assert result == ["touches protected paths: scripts/local-coder/run.py"]
