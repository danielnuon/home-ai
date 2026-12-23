"""Tests for _read_mutation_report faults in verify_gates (vg4)."""

import sys
from pathlib import Path
from unittest.mock import MagicMock

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import verify_gates  # noqa: E402


def _changed(path: str, old: str, new: str) -> str:
    """Return a unified diff that changes one line in *path*."""
    return (
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-{old}\n+{new}\n"
    )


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


class TestNoReportCases:
    """Fault 1 & 2: no-report text, bad JSON, non-dict, RecursionError."""

    def _run_mutation(self, report_text: str, modes: dict) -> tuple[bool, str | None]:
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"],
        }
        patch = _changed("src/aiplatform/x.py", "old", "new")
        protected_text = ""
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(return_value=report_text)
        return verify_gates.run_gates(
            front, patch, protected_text, runner, read_report, modes=modes
        )

    def _run_mutation_oserror(self, modes: dict) -> tuple[bool, str | None]:
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"],
        }
        patch = _changed("src/aiplatform/x.py", "old", "new")
        protected_text = ""
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(side_effect=OSError("missing"))
        return verify_gates.run_gates(
            front, patch, protected_text, runner, read_report, modes=modes
        )

    def _enforce_modes(self) -> dict:
        return {"diff": "enforce", "red": "enforce", "mutation": "enforce"}

    def _advisory_modes(self) -> dict:
        return {"diff": "enforce", "red": "enforce", "mutation": "advisory"}

    def test_no_report_default_mode(self) -> None:
        """Default modes: no report gives advisory no report."""
        modes = self._advisory_modes()
        for text in [
            "",
            "5",
            "null",
            "[]",
            "[" * 100000,
            '{"score": 1}',
            '{"passed": "false", "score": 0.1}',
            '{"passed": null}',
            '{"passed": 1}',
        ]:
            passed, note = self._run_mutation(text, modes)
            assert passed is True
            assert note == "advisory mutation: no report"

    def test_no_report_enforce_mode(self) -> None:
        """Enforce modes: no report gives enforced no report."""
        modes = self._enforce_modes()
        for text in [
            "",
            "5",
            "null",
            "[]",
            "[" * 100000,
            '{"score": 1}',
            '{"passed": "false", "score": 0.1}',
            '{"passed": null}',
            '{"passed": 1}',
        ]:
            passed, note = self._run_mutation(text, modes)
            assert passed is False
            assert note == "mutation: no report"

    def test_no_report_oserror_default_mode(self) -> None:
        """OSError in default modes: advisory no report."""
        modes = self._advisory_modes()
        passed, note = self._run_mutation_oserror(modes)
        assert passed is True
        assert note == "advisory mutation: no report"

    def test_no_report_oserror_enforce_mode(self) -> None:
        """OSError in enforce modes: enforced no report."""
        modes = self._enforce_modes()
        passed, note = self._run_mutation_oserror(modes)
        assert passed is False
        assert note == "mutation: no report"


class TestScoreMinValidation:
    """Fault 4: score and min must be int/float but not bool."""

    def test_score_secret_min_bool(self) -> None:
        """Score is string, min is bool: both become ?."""
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"],
        }
        patch = _changed("src/aiplatform/x.py", "old", "new")
        protected_text = ""
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(return_value='{"passed": false, "score": "SECRET", "min": true}')
        modes = {"diff": "enforce", "red": "enforce", "mutation": "advisory"}
        passed, note = verify_gates.run_gates(
            front, patch, protected_text, runner, read_report, modes=modes
        )
        assert passed is True
        assert note == "advisory mutation: score ? under ?"

    def test_passed_true_score_string(self) -> None:
        """Passed true with non-numeric score: score becomes ?."""
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"],
        }
        patch = _changed("src/aiplatform/x.py", "old", "new")
        protected_text = ""
        runner = MagicMock(return_value=(0, ""))
        read_report = MagicMock(return_value='{"passed": true, "score": "SECRET"}')
        modes = {"diff": "enforce", "red": "enforce", "mutation": "advisory"}
        passed, note = verify_gates.run_gates(
            front, patch, protected_text, runner, read_report, modes=modes
        )
        assert passed is True
        assert note == "mutation: score ?"


class TestTimeout:
    """Exit code 124 gives timed out message."""

    def test_timeout_default_mode(self) -> None:
        """Timeout in default modes: advisory timed out."""
        front = {
            "kind": "feature",
            "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"],
        }
        patch = _changed("src/aiplatform/x.py", "old", "new")
        protected_text = ""
        runner = MagicMock(return_value=(124, ""))
        read_report = MagicMock()
        modes = {"diff": "enforce", "red": "enforce", "mutation": "advisory"}
        passed, note = verify_gates.run_gates(
            front, patch, protected_text, runner, read_report, modes=modes
        )
        assert passed is True
        assert note == "advisory mutation: timed out"


class TestRedAdvisory:
    """Red check in advisory mode."""

    def test_red_advisory(self) -> None:
        """Red check in advisory mode: advisory red check note."""
        front = {"red": "true"}
        patch = _created("tests/aiplatform/test_a.py", ["x = 1"])
        protected_text = ""
        runner = MagicMock(return_value=(0, "== 2 passed in 0.1s =="))
        read_report = MagicMock()
        modes = {"diff": "enforce", "red": "advisory", "mutation": "advisory"}
        passed, note = verify_gates.run_gates(
            front, patch, protected_text, runner, read_report, modes=modes
        )
        assert passed is True
        assert note == "advisory red check: exit 0, want 1"
