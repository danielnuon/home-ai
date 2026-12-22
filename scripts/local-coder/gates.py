"""The factory's deterministic gates on a returned patch (spec v2 §9.3.1 steps 7-8, §9.3.3).

``task_queue.verify`` calls these after a task's own checks pass in the fresh sandbox. They read
only the patch, the spec's front matter and the protected-path list from the task's base commit,
never anything the agent wrote outside the patch. A problem sends the task back like a failed
check. An R2 task skips the protected-path and test-weakening refusals because it always waits
for an independent review; its note says so.
"""

from collections.abc import Sequence

CODE_KINDS = ("feature", "fix")
"""Task kinds whose changed source lines get the mutation gate."""
MIN_MUTATION_SCORE = 0.8
"""Share of mutants on changed lines the tests must kill (spec v2 §9.3.1 step 7)."""
MUTANT_TIMEOUT_S = 120
"""Seconds one mutant's test run may take."""


def gate_problems(patch: str, risk: str, protected_text: str) -> list[str]:
    """Why a patch may not pass on local review alone; empty when it may.

    Parses ``patch`` with ``diffcheck.parse_diff``. Unless ``risk == "R2"``, adds one problem
    ``"weakens tests: <detail>"`` per entry of ``diffcheck.weakened_tests`` and one problem
    ``"touches protected paths: <a>, <b>"`` (sorted, comma-separated) when
    ``diffcheck.protected_hits`` of every ``FileDiff.path`` in the patch against
    ``diffcheck.load_patterns(protected_text)`` is non-empty.

    Args:
        patch: The task's ``patch.diff`` text.
        risk: The task's ``risk`` front matter: ``"R0"``, ``"R1"`` or ``"R2"``; anything else
            counts as R1.
        protected_text: ``config/factory/protected_paths.txt`` as it is on the task's base.

    Returns:
        The problems, in that order.

    Raises:
        ValueError: ``protected_text`` has a refused pattern (from ``load_patterns``); the queue
            treats that as a failed gate, never as a pass.
    """
    import diffcheck

    files = diffcheck.parse_diff(patch)
    problems: list[str] = []

    if risk != "R2":
        for detail in diffcheck.weakened_tests(files):
            problems.append(f"weakens tests: {detail}")

        try:
            patterns = diffcheck.load_patterns(protected_text)
        except ValueError:
            raise

        paths = [fd.path for fd in files]
        hits = diffcheck.protected_hits(paths, patterns)
        if hits:
            problems.append(f"touches protected paths: {', '.join(hits)}")

    return problems


def mutation_args(
    kind: str, patch: str, allowed_paths: Sequence[str], out: str
) -> list[str] | None:
    """The ``mutate.py`` arguments for this task, or None when the gate does not apply.

    The gate applies when ``kind`` is in :data:`CODE_KINDS`, the patch changes at least one
    ``.py`` file under ``src/`` or ``scripts/``, and ``allowed_paths`` names at least one test
    file (``diffcheck.is_test_file``).

    Args:
        kind: The task's ``kind`` front matter.
        patch: The task's ``patch.diff`` text.
        allowed_paths: The spec's ``allowed_paths``.
        out: Where ``mutate.py`` writes its JSON report.

    Returns:
        ``["--repo", ".", "--diff", "patch.diff", "--tests", "python -m pytest -q -x <tests>",
        "--min", str(MIN_MUTATION_SCORE), "--timeout", str(MUTANT_TIMEOUT_S), "--out", out]``,
        where ``<tests>`` is the allowed test files, sorted and space-separated.
    """
    import diffcheck

    if kind not in CODE_KINDS:
        return None

    files = diffcheck.parse_diff(patch)

    # Check at least one .py file under src/ or scripts/
    has_py_in_src_or_scripts = any(
        fd.path.endswith(".py") and (fd.path.startswith("src/") or fd.path.startswith("scripts/"))
        for fd in files
    )
    if not has_py_in_src_or_scripts:
        return None

    # Check at least one test file in allowed_paths
    test_files = [p for p in allowed_paths if diffcheck.is_test_file(p)]
    if not test_files:
        return None

    tests = " ".join(sorted(test_files))
    return [
        "--repo",
        ".",
        "--diff",
        "patch.diff",
        "--tests",
        f"python -m pytest -q -x {tests}",
        "--min",
        str(MIN_MUTATION_SCORE),
        "--timeout",
        str(MUTANT_TIMEOUT_S),
        "--out",
        out,
    ]
