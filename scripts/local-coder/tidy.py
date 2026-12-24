"""The formatting pass that runs over the agent's files when its run ends.

Sorting imports and wrapping lines took up to a third of the steps of runs that hit their step
limit. The machine does it better, so ``run.py`` runs this inside the sandbox before it makes the
patch. The queue still runs every check of the spec afterwards.
"""

import shlex
from collections.abc import Iterable


def tidy_command(allowed: Iterable[str]) -> str:
    """The shell command that sorts imports and formats the Python files the spec allows.

    Unused imports stay: a test may import a fixture that only pytest uses.

    Args:
        allowed: The spec's ``allowed_paths``; folders and other kinds of file are skipped.

    Returns:
        The command, or ``""`` when no Python file is allowed.
    """
    files = [shlex.quote(path) for path in allowed if path.endswith(".py")]
    if not files:
        return ""
    # A listed file the agent never made is not an error; the checks judge what ruff leaves.
    return (
        f'for f in {" ".join(files)}; do [ -f "$f" ] || continue; '
        'ruff check -q --force-exclude --fix --unfixable F401 -- "$f"; '
        'ruff format -q --force-exclude -- "$f"; done; true'
    )
