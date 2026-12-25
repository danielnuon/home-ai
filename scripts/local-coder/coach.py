"""Help the coding agent finish: one command for every check, and a word when it goes in circles.

Reading 633 runs (2026-12-21 to 24) showed three ways finished or nearly finished work was lost.
The agent ran the spec's checks one at a time, fixing import order and line breaks by hand in
between; it met the same error again and again with the same kind of fix; and it ran out of steps
without knowing it was close. ``run.py`` uses this module for the parts a machine does better.

Nothing here decides whether a task passes: the queue runs the spec's checks again, itself, in a
fresh sandbox.
"""

import re
import shlex
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

from tidy import tidy_command

CHECKS_PATH = "/tmp/checks.sh"
"""Where the sandbox keeps the script that runs every check of the spec."""

SHOWN_CHARS = 1000
"""How much of a failing check's output the script prints: three of them fit in one observation."""

SAME_ERROR = 3
"""The same error this many times earns a note. Of the runs that got that far, 28 of 78 passed,
against 319 of 411 with one repeat or none."""

LATE = (0.7, 0.9)
"""Shares of the step or time limit after which the agent is told how much is left."""


def checks_script(checks: Iterable[str], allowed: Iterable[str]) -> str:
    """A script that tidies the allowed files, then runs every check and says what failed.

    Args:
        checks: The spec's check commands.
        allowed: The spec's ``allowed_paths``.

    Returns:
        The script's text, or ``""`` when the spec names no check.
    """
    commands = [str(check) for check in checks]
    if not commands:
        return ""
    lines = [
        "cd /work || exit 1",
        "export RUFF_OUTPUT_FORMAT=concise",
        tidy_command(allowed) or ":",
        "bad=0",
        "run() {",
        '  if sh -c "$1" > /tmp/check.out 2>&1; then echo "passed: $1"; return; fi',
        f'  bad=1; echo "FAILED: $1"; tail -c {SHOWN_CHARS} /tmp/check.out; echo',
        "}",
        *(f"run {shlex.quote(command)}" for command in commands),
        'if [ "$bad" = 0 ]; then',
        "  echo 'Every check passes. Go through the spec once more, point by point.'",
        "  echo 'If something is missing, add it. If not, submit now.'",
        "fi",
        "exit $bad",
    ]
    return "\n".join(lines) + "\n"


def install_command(script: str) -> str:
    """The shell command that puts ``script`` at :data:`CHECKS_PATH` in the sandbox."""
    return f"printf %s {shlex.quote(script)} > {CHECKS_PATH}"


def _signature(output: str) -> str:
    """The end of ``output`` without numbers and spacing, so a moved line is the same error."""
    return re.sub(r"0x[0-9a-f]+|\d+|\s+", "#", output[-300:])


class Coach:
    """Watches one run and gives the agent a note when it repeats itself or runs late."""

    def __init__(self) -> None:
        """Start with nothing seen."""
        self._errors: Counter[str] = Counter()
        self._late = list(LATE)

    def note(self, outputs: Iterable[Mapping[str, Any]], used: float, steps_left: int) -> str:
        """What to tell the agent after a step.

        Args:
            outputs: The step's command results, with ``returncode`` and ``output``.
            used: The share of the step or time limit that is gone, whichever is further.
            steps_left: Steps the agent still has.

        Returns:
            The note, or ``""`` when there is nothing to say.
        """
        notes = []
        for output in outputs:
            text = str(output.get("output") or "")
            if not output.get("returncode") or not text.strip():
                continue
            key = _signature(text)
            self._errors[key] += 1
            if self._errors[key] % SAME_ERROR == 0:
                notes.append(
                    f"You have now seen this same error {self._errors[key]} times, so your fixes "
                    "are not reaching its cause. Do not repeat the last fix. Read the lines the "
                    "error names, say in one line what you wrongly assumed, and change something "
                    "else: rewrite that part from scratch, or correct the test if the spec shows "
                    "that the test is wrong."
                )
        passed = [share for share in self._late if used >= share]
        if passed:
            self._late = [share for share in self._late if used < share]
            notes.append(
                f"{steps_left} steps are left, and time is limited too. Start nothing new: get "
                f"the checks to pass (`sh {CHECKS_PATH}`) and submit."
            )
        return "\n".join(notes)


def add_note(messages: list[dict[str, Any]], note: str) -> list[dict[str, Any]]:
    """Put ``note`` at the end of the last message, after any shortened command output."""
    if note and messages and isinstance(messages[-1].get("content"), str):
        messages[-1]["content"] += f"\n<note>\n{note}\n</note>"
    return messages
