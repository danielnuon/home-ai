"""Run one maintenance check with output-size limits.

Provides ``check_runner`` which returns the adapter callable expected by
``scan_batch.scan_batch``.
"""

from __future__ import annotations

import io
import os
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from aiplatform.jobs.scan_batch import Check
from aiplatform.jobs.scan_parse import PARSERS
from aiplatform.maintenance.findings import FindingRecord

MAX_OUTPUT: int = 2_000_000


def check_runner(root: Path, repo: str) -> Callable[[Check], tuple[int, tuple[FindingRecord, ...]]]:
    """Return an adapter that runs a single *Check* with output limits.

    Args:
        root: The working directory for the subprocess.
        repo: The repository name passed to the parser.

    Returns:
        A callable that accepts a ``Check`` and returns ``(exit_code, findings)``.
    """

    def _run(check: Check) -> tuple[int, tuple[FindingRecord, ...]]:
        """Execute *check.argv* and parse its output."""
        if check.name not in PARSERS:
            raise KeyError(check.name)

        parser = PARSERS[check.name]
        env = _build_env()

        with tempfile.TemporaryFile() as out_file:
            proc = subprocess.Popen(
                check.argv,
                stdin=subprocess.DEVNULL,
                stdout=out_file,
                stderr=subprocess.STDOUT,
                cwd=root,
                start_new_session=True,
                env=env,
            )

            pgid = proc.pid
            _wait_and_check(proc, pgid, check, out_file)

            exit_code = proc.returncode
            text = _read_output(out_file)

            findings = parser(text, repo)
            return (exit_code, findings)

    return _run


def _build_env() -> dict[str, str]:
    """Build the restricted environment dict."""
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "NO_COLOR": "1",
        "COLUMNS": "500",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _wait_and_check(
    proc: subprocess.Popen[bytes],
    pgid: int,
    check: Check,
    out_file: io.BufferedIOBase,
) -> None:
    """Wait for *proc* with polling, checking output size and timeout."""
    poll_interval = 0.2
    elapsed = 0.0

    while True:
        ret = proc.poll()
        if ret is not None:
            break
        if elapsed >= check.timeout_s:
            break
        try:
            out_file.seek(0, 2)
            size = os.fstat(out_file.fileno()).st_size
        except OSError:
            size = 0
        if size > MAX_OUTPUT:
            break
        time.sleep(poll_interval)
        elapsed += poll_interval

    _kill_process_group(pgid, proc)

    if elapsed >= check.timeout_s:
        raise TimeoutError(check.name)

    try:
        out_file.seek(0, 2)
        final_size = os.fstat(out_file.fileno()).st_size
    except OSError:
        final_size = 0

    if final_size > MAX_OUTPUT:
        raise TimeoutError(f"{check.name}: output over {MAX_OUTPUT} bytes")


def _kill_process_group(pgid: int, proc: subprocess.Popen[bytes]) -> None:
    """Kill the whole process group of *proc* with SIGKILL.

    Ignores ``ProcessLookupError`` and ``OSError``.
    """
    with suppress(ProcessLookupError):
        os.killpg(pgid, signal.SIGKILL)
    with suppress(OSError):
        proc.wait()


def _read_output(out_file: io.BufferedIOBase) -> str:
    """Read the output file and decode it."""
    out_file.seek(0)
    return out_file.read().decode(errors="replace")
