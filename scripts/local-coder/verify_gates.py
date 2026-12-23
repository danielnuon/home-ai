"""Runs the factory's gates inside ``task_queue.verify`` (spec v2 §9.3.1 steps 7-8, §9.3.3).

After a task's own checks pass in the fresh sandbox, ``verify`` calls :func:`run_gates` with
the spec's front matter, the patch, the protected-path list from the task's base and an
injected runner. Order: the diff gates (protected paths, test weakening), the red check for
specs marked ``red: true``, then the mutation gate on changed source lines. The runner is
injected so this file stays pure and testable; ``task_queue`` supplies one that runs each
command in the same no-network container as the checks. Queue tasks vg1 and vg2 write the
bodies; the docstrings, signatures and constants are pinned in
``tests/aiplatform/test_factory_contracts.py``.
"""

import shlex
from collections.abc import Callable, Mapping
from typing import Any, NoReturn

GATE_MODES = {"diff": "enforce", "red": "enforce", "mutation": "advisory"}
"""Per gate: ``"enforce"`` fails the attempt, ``"advisory"`` only adds the result to the note.
The mutation gate starts advisory until a day of queue data shows its pass rate and run time."""
MUTATE_SCRIPT = ".gate-mutate.py"
"""Where the queue copies ``scripts/local-coder/mutate.py`` from the task's base commit inside the
checked clone, so a patch can never change the gate that judges it."""
MUTATION_REPORT = ".mutation-report.json"
"""Where the mutation gate's report is written, relative to the checked clone."""
RED_TIMEOUT_S = 600
"""Seconds the red check's pytest run may take."""
MUTATION_TIMEOUT_S = 1800
"""Seconds the whole mutation run may take."""
NOTE_CAP = 300
"""Characters of gate notes kept in the task note."""

Runner = Callable[[str, bool, int], tuple[int, str]]
"""``run(command, on_base, timeout_s) -> (exit_code, output)``. ``on_base`` runs the command on
the task's base with only the patch's test files applied (the red check); otherwise on the
base with the whole patch applied. A timeout returns exit code 124."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def red_command(front: Mapping[str, Any], patch: str) -> str | None:
    """The red check's pytest command, or None when the spec does not ask for one.

    Applies only when ``str(front.get("red", "")).lower() == "true"`` (the queue's front matter
    parser keeps ``true`` as text). The command is
    ``"python -m pytest -q -p no:cacheprovider " + " ".join(files)`` where ``files`` are the
    paths of the files the patch creates (``diffcheck.parse_diff``, ``FileDiff.created``) that
    ``diffcheck.is_test_file`` accepts, sorted.

    Args:
        front: The spec's front matter.
        patch: The task's ``patch.diff`` text.

    Returns:
        The command, or None.

    Raises:
        ValueError: ``red`` is true but the patch creates no test file.
    """
    import diffcheck

    if str(front.get("red", "")).lower() != "true":
        return None

    files = diffcheck.parse_diff(patch)
    test_files = sorted(fd.path for fd in files if fd.created and diffcheck.is_test_file(fd.path))
    if not test_files:
        raise ValueError("red check: no new test file")
    return "python -m pytest -q -p no:cacheprovider " + " ".join(test_files)


def mutation_command(front: Mapping[str, Any], patch: str) -> str | None:
    """The mutation gate's command, or None when the gate does not apply.

    ``gates.mutation_args(str(front.get("kind", "")), patch, paths, MUTATION_REPORT)`` where
    ``paths`` is the list ``front.get("allowed_paths") or []`` plus the list
    ``front.get("tests") or []`` (a code task that may not change its tests names them in
    ``tests:``); when that is a list, the command is
    ``"python " + MUTATE_SCRIPT + " " + shlex.join(args)``.

    Args:
        front: The spec's front matter.
        patch: The task's ``patch.diff`` text.

    Returns:
        The command, or None.
    """
    import gates

    kind = str(front.get("kind", ""))
    allowed_paths = list(front.get("allowed_paths") or [])
    tests = list(front.get("tests") or [])
    paths = allowed_paths + tests

    args = gates.mutation_args(kind, patch, paths, MUTATION_REPORT)
    if args is None:
        return None
    return "python " + MUTATE_SCRIPT + " " + shlex.join(args)


def run_gates(  # noqa: PLR0913
    front: Mapping[str, Any],
    patch: str,
    protected_text: str,
    run: Runner,
    read_report: Callable[[], str],
    *,
    modes: Mapping[str, str] = GATE_MODES,
) -> tuple[bool, str]:
    """Run the gates in order and say whether the attempt passes, with a note.

    1. ``gates.gate_problems(patch, str(front.get("risk", "R1")), protected_text)``. A
       ``ValueError`` is a failure ``"protected list refused"`` whatever the mode. Problems
       fail when ``modes["diff"] == "enforce"``: note ``"gate: " + "; ".join(problems)``.
    2. :func:`red_command`. A ``ValueError`` fails with ``"red check: no new test file"``.
       Otherwise, if a command, ``run(cmd, True, RED_TIMEOUT_S)`` and
       ``diffcheck.red_ok(code, output)``; a refusal fails (when enforced) with
       ``"red check: <reason>"``.
    3. :func:`mutation_command`. If a command, ``run(cmd, False, MUTATION_TIMEOUT_S)``, then
       ``json.loads(read_report())``. Exit 124 is ``"mutation: timed out"``; an unreadable
       report or one without a boolean ``passed`` is ``"mutation: no report"``; ``passed``
       false is ``"mutation: score <score> under <min>"``. Each fails only when enforced.

    The first enforced failure stops the run. Advisory results and passes are joined with
    ``"; "`` into the note (``"mutation: score 0.92"``, ``"advisory mutation: score 0.6 under
    0.8"``); an R2 task's note ends with ``"R2: waits for independent review"``. The note is
    cut to :data:`NOTE_CAP` characters. Output from ``run`` never goes into the note.

    Args:
        front: The spec's front matter.
        patch: The task's ``patch.diff`` text.
        protected_text: ``config/factory/protected_paths.txt`` from the task's base commit.
        run: Runs one command in the sandbox (see :data:`Runner`).
        read_report: Returns the mutation report's text; raises ``OSError`` when it is missing.
        modes: Per-gate modes; :data:`GATE_MODES` by default.

    Returns:
        (passed, note).
    """
    _ = front, patch, protected_text, run, read_report, modes
    _not_written("vg2-run-gates")
