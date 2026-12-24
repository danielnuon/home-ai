"""Tests for red_command and mutation_command in verify_gates."""

import shlex
import subprocess
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))  # integrator imports its siblings by name

import diffcheck  # noqa: E402
import gates  # noqa: E402
import verify_gates  # noqa: E402


def _created(path: str, lines: list[str]) -> str:
    """Return a unified diff that creates *path* with the given lines."""
    hunk = "\n".join(f"+{line}" for line in lines)
    return (
        f"diff --git a/{path} b/{path}\n"
        f"new file mode 100644\n"
        f"--- /dev/null\n"
        f"+++ b/{path}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
        f"{hunk}\n"
    )


def _changed(path: str, old: str, new: str) -> str:
    """Return a unified diff that changes one line in *path*."""
    return (
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-{old}\n+{new}\n"
    )


class TestRedCommand:
    """Tests for red_command."""

    def test_red_true_creates_test_files(self) -> None:
        """red=true with created test files returns sorted pytest command."""
        patch = _created("tests/aiplatform/test_b.py", ["def test_b(): pass"])
        patch += _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        result = verify_gates.red_command({"red": "true"}, patch)
        assert result == (
            "python -m pytest -p no:cacheprovider "
            "tests/aiplatform/test_a.py tests/aiplatform/test_b.py"
        )

    def test_red_true_string(self) -> None:
        """'True' counts as true."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        result = verify_gates.red_command({"red": "True"}, patch)
        assert result is not None
        assert "test_a.py" in result

    def test_red_true_bool(self) -> None:
        """True (bool) counts as true."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        result = verify_gates.red_command({"red": True}, patch)
        assert result is not None
        assert "test_a.py" in result

    def test_red_false_returns_none(self) -> None:
        """red=false returns None even when patch creates a test file."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        assert verify_gates.red_command({"red": "false"}, patch) is None

    def test_red_no_returns_none(self) -> None:
        """red=no returns None even when patch creates a test file."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        assert verify_gates.red_command({"red": "no"}, patch) is None

    def test_red_missing_returns_none(self) -> None:
        """Missing red key returns None."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        assert verify_gates.red_command({}, patch) is None

    def test_changed_test_file_not_included(self) -> None:
        """A changed (not created) test file is not included; red=true raises."""
        patch = _changed("tests/aiplatform/test_a.py", "old", "new")
        with pytest.raises(ValueError):
            verify_gates.red_command({"red": "true"}, patch)

    def test_created_non_test_file_not_included(self) -> None:
        """A created non-test file is not included; red=true raises."""
        patch = _created("src/aiplatform/x.py", ["pass"])
        with pytest.raises(ValueError):
            verify_gates.red_command({"red": "true"}, patch)

    def test_red_true_no_test_file_raises(self) -> None:
        """red=true with no created test file raises ValueError."""
        patch = _created("src/aiplatform/x.py", ["pass"])
        try:
            verify_gates.red_command({"red": "true"}, patch)
        except ValueError:
            pass
        else:
            pytest.fail("Expected ValueError")


def test_the_red_check_accepts_what_pytest_prints(tmp_path: Path) -> None:
    """A test that fails on the base passes the red check; pytest -q would leave out the frame."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_new.py").write_text("def test_new() -> None:\n    assert False\n")
    patch = _created("tests/test_new.py", ["def test_new() -> None:", "    assert False"])
    command = verify_gates.red_command({"red": "true"}, patch)
    assert command is not None
    done = subprocess.run(
        [sys.executable, *shlex.split(command)[1:]],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert diffcheck.red_ok(done.returncode, done.stdout) == (True, "1 failed on the base")


class TestMutationCommand:
    """Tests for mutation_command."""

    def test_mutation_feature(self) -> None:
        """kind=feature with allowed_paths returns mutation command."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"],
        }
        result = verify_gates.mutation_command(front, patch)
        assert result is not None
        assert result.startswith("python " + verify_gates.MUTATE_SCRIPT + " ")
        parts = shlex.split(result)
        expected_args = gates.mutation_args(
            "feature", patch, front["allowed_paths"], verify_gates.MUTATION_REPORT
        )
        assert parts[2:] == expected_args

    def test_mutation_test_kind_returns_none(self) -> None:
        """kind=test returns None."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {"kind": "test", "allowed_paths": ["tests/aiplatform/test_x.py"]}
        assert verify_gates.mutation_command(front, patch) is None

    def test_mutation_missing_kind_returns_none(self) -> None:
        """Missing kind returns None."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {"allowed_paths": ["tests/aiplatform/test_x.py"]}
        assert verify_gates.mutation_command(front, patch) is None

    def test_mutation_missing_allowed_paths_returns_none(self) -> None:
        """Missing allowed_paths returns None."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {"kind": "feature"}
        assert verify_gates.mutation_command(front, patch) is None

    def test_mutation_with_tests_list(self) -> None:
        """A code task names its tests in tests: gives same command."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py"],
            "tests": ["tests/aiplatform/test_x.py"],
        }
        result = verify_gates.mutation_command(front, patch)
        assert result is not None
        parts = shlex.split(result)
        expected_args = gates.mutation_args(
            "feature",
            patch,
            front["allowed_paths"] + front["tests"],
            verify_gates.MUTATION_REPORT,
        )
        assert parts[2:] == expected_args

    def test_mutation_without_tests_returns_none(self) -> None:
        """Without tests in allowed_paths, mutation returns None."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {"kind": "feature", "allowed_paths": ["src/aiplatform/x.py"]}
        assert verify_gates.mutation_command(front, patch) is None

    def test_test_command_quoting(self) -> None:
        """The test-command argument survives shlex.split as one item."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"],
        }
        result = verify_gates.mutation_command(front, patch)
        assert result is not None
        parts = shlex.split(result)
        assert "python -m pytest -q -x tests/aiplatform/test_x.py" in parts
