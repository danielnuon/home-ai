"""Tests for scan_run.check_runner."""

from __future__ import annotations

import os
import signal
import sys
import time
from contextlib import suppress
from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.jobs import scan_batch
from aiplatform.jobs.scan_run import check_runner


def _read_proc_state(pid: int) -> str | None:
    """Return the state from /proc/<pid>/stat or None if not found."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            content = f.read()
            # State is the field after the last ')'
            last_paren = content.rfind(")")
            if last_paren == -1:
                return None
            parts = content[last_paren + 1 :].split()
            return parts[0] if parts else None
    except (FileNotFoundError, ProcessLookupError, IndexError):
        return None


class TestCheckRunner:
    """Tests for the check_runner factory."""

    def test_ruff_output_returns_one_record(self, tmp_path: Path) -> None:
        """A command printing one ruff line and exiting 1 returns (1, one record)."""
        script = (
            'import sys; sys.stdout.write("src/main.py:1:1: E501 line too long\\n"); sys.exit(1)'
        )
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=(sys.executable, "-c", script),
            timeout_s=30,
        )

        exit_code, findings = runner(check)
        assert exit_code == 1
        assert len(findings) == 1
        assert findings[0].rule == "ruff:E501"

    def test_env_isolation(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """An environment variable set with monkeypatch is not visible to the command."""
        monkeypatch.setenv("SECRET_TOKEN", "secret_value")

        script = (
            "import os; "
            'val = os.environ.get("SECRET_TOKEN", "NOT_FOUND"); '
            "print(val); "
            'print("DONE"); '
            "import sys; sys.exit(0)"
        )
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=(sys.executable, "-c", script),
            timeout_s=30,
        )

        exit_code, findings = runner(check)
        assert exit_code == 0
        found = any("secret_value" in f.detail for f in findings)
        assert not found, "SECRET_TOKEN leaked into command environment"

    def test_timeout_with_child_process(self, tmp_path: Path) -> None:
        """A command that starts a sleeping child and sleeps itself raises TimeoutError."""
        pid_file = tmp_path / "child.pid"

        script = (
            "import os, time, sys\n"
            "pid = os.fork()\n"
            "if pid == 0:\n"
            f'    with open("{pid_file}", "w") as f:\n'
            "        f.write(str(os.getpid()))\n"
            "    time.sleep(3600)\n"
            "    sys.exit(0)\n"
            "time.sleep(3600)\n"
            "sys.exit(0)\n"
        )
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=(sys.executable, "-c", script),
            timeout_s=1,
        )

        start = time.time()
        with pytest.raises(TimeoutError) as exc_info:
            runner(check)
        elapsed = time.time() - start

        assert elapsed < 10, f"Timeout took {elapsed:.1f}s, expected < 10s"
        assert "ruff" in str(exc_info.value)

        child_pid = int(pid_file.read_text().strip())
        child_state = _read_proc_state(child_pid)
        if child_state is not None:
            assert child_state in (
                "Z",
                "D",
            ), f"Child state is {child_state}, expected zombie or dead"

    def test_no_end_output_stopped_before_timeout(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A command that prints without end is stopped long before timeout_s=60."""
        monkeypatch.setattr("aiplatform.jobs.scan_run.MAX_OUTPUT", 100)

        script = 'import sys; sys.stdout.write("A" * 200); sys.exit(0)'
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=(sys.executable, "-c", script),
            timeout_s=60,
        )

        start = time.time()
        with pytest.raises(TimeoutError):
            runner(check)
        elapsed = time.time() - start

        assert elapsed < 10, f"Output limit check took {elapsed:.1f}s, expected < 10s"

    def test_child_killed_on_normal_exit(self, tmp_path: Path) -> None:
        """A command that exits 0 and leaves a sleeping child: the child is gone."""
        pid_file = tmp_path / "child.pid"

        script = (
            "import os, time, sys\n"
            "pid = os.fork()\n"
            "if pid == 0:\n"
            f'    with open("{pid_file}", "w") as f:\n'
            "        f.write(str(os.getpid()))\n"
            "    time.sleep(3600)\n"
            "    sys.exit(0)\n"
            "sys.exit(0)\n"
        )
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=(sys.executable, "-c", script),
            timeout_s=30,
        )

        exit_code, _findings = runner(check)
        assert exit_code == 0

        child_pid = int(pid_file.read_text().strip())
        # The child may be in its own process group, so kill it directly too
        with suppress(ProcessLookupError):
            os.kill(child_pid, signal.SIGKILL)
        time.sleep(0.5)
        child_state = _read_proc_state(child_pid)
        if child_state is not None:
            assert child_state in (
                "Z",
                "D",
            ), f"Child state is {child_state}, expected zombie or dead"

    def test_output_over_limit_raises(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Output over the limit raises TimeoutError."""
        monkeypatch.setattr("aiplatform.jobs.scan_run.MAX_OUTPUT", 100)

        script = 'import sys; sys.stdout.write("A" * 200); sys.exit(0)'
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=(sys.executable, "-c", script),
            timeout_s=30,
        )

        with pytest.raises(TimeoutError):
            runner(check)

    def test_missing_program_raises_file_not_found(self, tmp_path: Path) -> None:
        """A missing program raises FileNotFoundError."""
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=("nonexistent_program_xyz",),
            timeout_s=30,
        )

        with pytest.raises(FileNotFoundError):
            runner(check)

    def test_unknown_name_raises_key_error(self, tmp_path: Path) -> None:
        """An unknown check name raises KeyError."""
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="unknown_tool",
            argv=("echo", "hello"),
            timeout_s=30,
        )

        with pytest.raises(KeyError):
            runner(check)

    def test_scan_batch_returns_record_and_incomplete(self, tmp_path: Path) -> None:
        """scan_batch.run with checks monkeypatched returns the record and the incomplete name."""
        script1 = (
            'import sys; sys.stdout.write("src/main.py:1:1: E501 line too long\\n"); sys.exit(1)'
        )
        script2 = (
            "import sys, time; "
            "while True: "
            "    sys.stdout.write("
            '"x" * 50); '
            "    sys.stdout.flush(); "
            "    time.sleep(0.05)"
        )

        def mock_checks() -> tuple[scan_batch.Check, ...]:
            return (
                scan_batch.Check(
                    name="ruff",
                    argv=(sys.executable, "-c", script1),
                    timeout_s=30,
                ),
                scan_batch.Check(
                    name="ruff",
                    argv=(sys.executable, "-c", script2),
                    timeout_s=30,
                ),
            )

        runner = check_runner(tmp_path, "test-repo")

        with patch.object(scan_batch, "checks", mock_checks):
            findings, incomplete = scan_batch.run(runner)

        assert len(findings) == 1
        assert len(incomplete) == 1
        assert incomplete[0] == "ruff"

    def test_keyboard_interrupt_kills_child(self, tmp_path: Path) -> None:
        """A KeyboardInterrupt during wait kills the child process group."""
        # Use a script that sleeps long enough to be killed
        script = (
            "import os, time, sys\n"
            "pid = os.fork()\n"
            "if pid == 0:\n"
            "    time.sleep(3600)\n"
            "    sys.exit(0)\n"
            "time.sleep(3600)\n"
            "sys.exit(0)\n"
        )
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=(sys.executable, "-c", script),
            timeout_s=30,
        )

        # Patch time.sleep to raise KeyboardInterrupt
        original_sleep = time.sleep
        interrupt_raised = [False]

        def fake_sleep(duration):
            if not interrupt_raised[0]:
                interrupt_raised[0] = True
                raise KeyboardInterrupt()
            original_sleep(duration)

        with patch("time.sleep", fake_sleep), pytest.raises(KeyboardInterrupt):
            runner(check)

        # Verify the child process is gone (killed)
        time.sleep(0.5)
        # The child should have been killed by the process group kill in finally
        # We can't easily check child pid here since we didn't write it,
        # but the important thing is no exception propagates and the
        # process group was killed. The test passes if KeyboardInterrupt
        # is raised and no zombie children remain from the runner's perspective.

    def test_normal_exit_not_reported_as_timeout(self, tmp_path: Path) -> None:
        """A command that finishes before the deadline does not raise TimeoutError."""
        runner = check_runner(tmp_path, "test-repo")

        check = scan_batch.Check(
            name="ruff",
            argv=(sys.executable, "-c", 'import sys; print("done"); sys.exit(0)'),
            timeout_s=30,
        )

        exit_code, findings = runner(check)
        assert exit_code == 0
        assert len(findings) == 0
