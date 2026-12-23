"""Tests for run_gates in verify_gates."""

import sys
from pathlib import Path
from unittest.mock import MagicMock

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))  # integrator imports its siblings by name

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


class TestDiffStep:
    """Tests for the diff gate (protected paths, test weakening)."""

    def test_clean_patch_no_red_non_code_kind(self) -> None:
        """A clean patch with no red flag and a non-code kind passes with empty note."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {"kind": "bugfix"}
        protected_text = ""
        runner = MagicMock()
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(front, patch, protected_text, runner, read_report)
        assert passed is True
        assert note == ""
        runner.assert_not_called()
        read_report.assert_not_called()

    def test_protected_path_r1_fails(self) -> None:
        """A patch touching config/factory/x.txt with protected text fails for R1."""
        patch = _created("config/factory/x.txt", ["data"])
        protected_text = "config/factory/\n"
        front = {"kind": "feature", "risk": "R1"}
        runner = MagicMock()
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(front, patch, protected_text, runner, read_report)
        assert passed is False
        assert note.startswith("gate: touches protected paths")
        runner.assert_not_called()
        read_report.assert_not_called()

    def test_protected_path_r2_passes_with_review_note(self) -> None:
        """The same patch with risk R2 passes and the note ends with the review note."""
        patch = _created("config/factory/x.txt", ["data"])
        protected_text = "config/factory/\n"
        front = {"kind": "feature", "risk": "R2"}
        runner = MagicMock()
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(front, patch, protected_text, runner, read_report)
        assert passed is True
        assert note.endswith("R2: waits for independent review")
        runner.assert_not_called()
        read_report.assert_not_called()

    def test_protected_text_refused_pattern(self) -> None:
        r"""Protected text '../x\\n' fails with exactly 'protected list refused'."""
        patch = _created("src/aiplatform/x.py", ["data"])
        protected_text = "../x\n"
        front = {"kind": "feature"}
        runner = MagicMock()
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(
            front,
            patch,
            protected_text,
            runner,
            read_report,
            modes={"diff": "advisory", "red": "advisory", "mutation": "advisory"},
        )
        assert passed is False
        assert note == "protected list refused"
        runner.assert_not_called()
        read_report.assert_not_called()

    def test_advisory_diff_passes_with_prefix(self) -> None:
        """Advisory diff mode: protected-path problem passes with advisory prefix."""
        patch = _created("config/factory/x.txt", ["data"])
        protected_text = "config/factory/\n"
        front = {"kind": "feature", "risk": "R1"}
        runner = MagicMock()
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(
            front,
            patch,
            protected_text,
            runner,
            read_report,
            modes={"diff": "advisory", "red": "advisory", "mutation": "advisory"},
        )
        assert passed is True
        assert note.startswith("advisory gate: touches protected paths")


class TestRedStep:
    """Tests for the red check gate."""

    def test_red_true_with_test_file(self) -> None:
        """Red check with a created test file calls the runner with on_base=True."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        front = {"red": "true"}
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock()

        verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "enforce", "mutation": "advisory"},
        )
        assert runner.call_count == 1
        call_args = runner.call_args
        assert call_args[0][1] is True  # on_base
        assert call_args[0][2] == verify_gates.RED_TIMEOUT_S

    def test_red_passes_with_failed_tests(self) -> None:
        """(1, '== 2 failed in 0.1s ==') passes with note 'red check: 2 failed on the base'."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        front = {"red": "true"}
        runner = MagicMock(return_value=(1, "== 2 failed in 0.1s =="))
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "enforce", "mutation": "advisory"},
        )
        assert passed is True
        assert note == "red check: 2 failed on the base"

    def test_red_fails_with_exit_0(self) -> None:
        """(0, '== 2 passed in 0.1s ==') fails with 'red check: exit 0, want 1'."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        front = {"red": "true"}
        runner = MagicMock(return_value=(0, "== 2 passed in 0.1s =="))
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "enforce", "mutation": "advisory"},
        )
        assert passed is False
        assert note == "red check: exit 0, want 1"

    def test_red_no_test_file(self) -> None:
        """Red flag with no created test file fails with 'red check: no new test file'."""
        patch = _changed("src/aiplatform/x.py", "old", "new")
        front = {"red": "true"}
        runner = MagicMock()
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "enforce", "mutation": "advisory"},
        )
        assert passed is False
        assert note == "red check: no new test file"
        runner.assert_not_called()


class TestMutationStep:
    """Tests for the mutation gate."""

    def _make_mutation_patch(self) -> str:
        """Create a patch that triggers mutation."""
        return _changed("src/aiplatform/x.py", "old", "new")

    def test_mutation_passes_with_good_report(self) -> None:
        """Report with passed true and score 0.92 gives note with mutation score."""
        patch = self._make_mutation_patch()
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py"],
            "tests": ["tests/aiplatform/test_x.py"],
        }
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(return_value='{"passed": true, "score": 0.92, "min": 0.8}')

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "advisory", "mutation": "advisory"},
        )
        assert passed is True
        assert "mutation: score 0.92" in note
        assert runner.call_count == 1
        assert runner.call_args[0][1] is False  # on_base
        assert runner.call_args[0][2] == verify_gates.MUTATION_TIMEOUT_S

    def test_mutation_advisory_fails(self) -> None:
        """Default modes (advisory) with failed mutation passes with advisory prefix."""
        patch = self._make_mutation_patch()
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py"],
            "tests": ["tests/aiplatform/test_x.py"],
        }
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(return_value='{"passed": false, "score": 0.6, "min": 0.8}')

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
        )
        assert passed is True
        assert "advisory mutation: score 0.6 under 0.8" in note

    def test_mutation_enforce_fails(self) -> None:
        """Enforced modes with failed mutation fails with the note."""
        patch = self._make_mutation_patch()
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py"],
            "tests": ["tests/aiplatform/test_x.py"],
        }
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(return_value='{"passed": false, "score": 0.6, "min": 0.8}')

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "enforce", "red": "enforce", "mutation": "enforce"},
        )
        assert passed is False
        assert note == "mutation: score 0.6 under 0.8"

    def test_mutation_timed_out(self) -> None:
        """Exit 124 gives 'mutation: timed out'."""
        patch = self._make_mutation_patch()
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py"],
            "tests": ["tests/aiplatform/test_x.py"],
        }
        runner = MagicMock(return_value=(124, ""))
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "advisory", "mutation": "enforce"},
        )
        assert passed is False
        assert note == "mutation: timed out"

    def test_mutation_oserror(self) -> None:
        """read_report raising OSError gives 'mutation: no report'."""
        patch = self._make_mutation_patch()
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py"],
            "tests": ["tests/aiplatform/test_x.py"],
        }
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(side_effect=OSError("missing"))

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "advisory", "mutation": "enforce"},
        )
        assert passed is False
        assert note == "mutation: no report"

    def test_mutation_invalid_json(self) -> None:
        """Invalid JSON gives 'mutation: no report'."""
        patch = self._make_mutation_patch()
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py"],
            "tests": ["tests/aiplatform/test_x.py"],
        }
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(return_value="not json")

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "advisory", "mutation": "enforce"},
        )
        assert passed is False
        assert note == "mutation: no report"

    def test_mutation_no_passed_key(self) -> None:
        """Report without 'passed' key gives 'mutation: no report'."""
        patch = self._make_mutation_patch()
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py"],
            "tests": ["tests/aiplatform/test_x.py"],
        }
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(return_value='{"score": 1}')

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "advisory", "mutation": "enforce"},
        )
        assert passed is False
        assert note == "mutation: no report"


class TestGateOrdering:
    """Tests for gate ordering and stop-on-first-enforced-failure."""

    def test_enforced_red_stops_mutation(self) -> None:
        """An enforced red failure stops the run: runner called once, mutation never runs."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        front = {"red": "true"}
        runner = MagicMock(return_value=(0, "== 2 passed in 0.1s =="))
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "enforce", "mutation": "enforce"},
        )
        assert passed is False
        assert runner.call_count == 1
        # mutation_command should not have been called, so runner was only called for red
        assert "red check: exit 0, want 1" in note


class TestOutputIsolation:
    """Tests that runner output never reaches the note."""

    def test_runner_output_not_in_note(self) -> None:
        """Runner output SECRET-OUTPUT never reaches the note."""
        patch = _created("tests/aiplatform/test_a.py", ["def test_a(): pass"])
        front = {"red": "true"}
        runner = MagicMock(return_value=(1, "SECRET-OUTPUT"))
        read_report = MagicMock()

        _passed, note = verify_gates.run_gates(
            front,
            patch,
            "",
            runner,
            read_report,
            modes={"diff": "advisory", "red": "enforce", "mutation": "advisory"},
        )
        assert "SECRET-OUTPUT" not in note
        assert "SECRET-OUTPUT" not in note


class TestNoteCap:
    """Tests for note length capping."""

    def test_note_capped_to_note_cap(self) -> None:
        """A note longer than NOTE_CAP is cut to exactly that length."""
        # Build many protected paths in advisory mode to create a long note
        protected_lines = []
        for i in range(50):
            protected_lines.append(f"protected/path{i}/\n")
        protected_text = "".join(protected_lines)

        # Create a patch that touches all those paths
        patch_parts = []
        for i in range(50):
            patch_parts.append(_created(f"protected/path{i}/x.txt", ["data"]))
        patch = "\n".join(patch_parts)

        front = {"kind": "feature", "risk": "R1"}
        runner = MagicMock()
        read_report = MagicMock()

        passed, note = verify_gates.run_gates(
            front,
            patch,
            protected_text,
            runner,
            read_report,
            modes={"diff": "advisory", "red": "advisory", "mutation": "advisory"},
        )
        assert passed is True
        assert len(note) == verify_gates.NOTE_CAP
        assert note.startswith("advisory gate: touches protected paths")
