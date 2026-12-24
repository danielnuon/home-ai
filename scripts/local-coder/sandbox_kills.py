"""Whether a coding sandbox ran out of memory, per attempt (ADR-0002).

Adding build agents may not make sandboxes run out of memory. The kernel kills one process, often
a test run inside a longer command, so the command's own exit code can hide it. The sandbox's
memory group counts every kill, and ``run.py`` reads that count just before it removes the
sandbox. Exit code 137 is counted as well, because it still shows a kill when the whole container
went with it and there is nothing left to read.

Standard library only, so the queue and the tests can import it without mini-swe-agent.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable, Mapping
from typing import Any

EVENTS = "/sys/fs/cgroup/memory.events"
"""The sandbox's own memory group, as the container sees it; it can't write there."""

KILLED = 137
"""The exit code of a process ended by signal 9, which is how the kernel frees memory."""

_OOM_KILL = re.compile(r"oom_kill (\d{1,9})", re.ASCII)


def oom_kills(container: str | None, run: Callable[..., Any] = subprocess.run) -> int | None:
    """How many processes in ``container`` the kernel killed for memory. Never raises.

    Args:
        container: The container's id; None when it never started.
        run: Runs a command, as ``subprocess.run`` does.

    Returns:
        The count, or None when it can't be read, such as after the container itself was killed.
    """
    if not container:
        return None
    command = ["docker", "exec", container, "cat", EVENTS]
    try:
        done = run(command, capture_output=True, text=True, errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    for line in done.stdout.splitlines():
        found = _OOM_KILL.fullmatch(line)
        if found:
            return int(found.group(1))
    return None


def killed(outputs: Iterable[Mapping[str, Any]]) -> int:
    """How many of a step's commands ended with exit code 137.

    Args:
        outputs: The commands' results, each with its ``returncode``.

    Returns:
        The count.
    """
    return sum(output.get("returncode") == KILLED for output in outputs)


def metrics_fields(outcome: Mapping[str, Any]) -> dict[str, int | None]:
    """The attempt's two memory numbers for ``metrics.jsonl``.

    Args:
        outcome: The attempt's outcome, with what ``run.py`` returned as ``sandbox``.

    Returns:
        ``oom_kills`` and ``exit_137``; None for a number that is missing or not a count. A
        check that the queue ran itself and that ended with 137 adds one to ``exit_137``.
    """
    sandbox = outcome.get("sandbox")
    found: dict[str, int | None] = {}
    for key in ("oom_kills", "exit_137"):
        value = sandbox.get(key) if isinstance(sandbox, Mapping) else None
        found[key] = value if type(value) is int and value >= 0 else None
    if str(outcome.get("note", "")).endswith(f"(exit {KILLED})"):
        found["exit_137"] = (found["exit_137"] or 0) + 1
    return found
