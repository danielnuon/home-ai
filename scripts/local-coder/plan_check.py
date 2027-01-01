"""Tell the planner, in its sandbox, what the queue would refuse in its plan.

``run.py`` copies this file and the two it needs into the sandbox (:func:`install_commands`), and
the planner runs the copy from the repository's folder (``work_plan.PLAN_CHECK``). The rules are
``work_plan``'s; the queue applies them again to the finished answer, against the commit the planner
started on, so nothing that happens in the sandbox can loosen them.
"""

import shlex
import sys
from pathlib import Path

import diffcheck
import work_plan

RULES = "config/factory/protected_paths.txt"
COPIED = ("plan_check.py", "work_plan.py", "diffcheck.py")
"""The files the check needs; anything one of them imports from this folder belongs here too."""


def install_commands() -> list[str]:
    """The shell commands that copy the running queue's rules into a planner's sandbox.

    Returns:
        One command that makes ``work_plan.RULES_DIR``, then one for each file: a single command
        line can't hold them all.
    """
    here = Path(__file__).resolve().parent
    return [f"mkdir -p {work_plan.RULES_DIR}"] + [
        f"printf %s {shlex.quote((here / name).read_text())} > {work_plan.RULES_DIR}/{name}"
        for name in COPIED
    ]


def found(text: str, root: Path) -> list[str]:
    """What is wrong with a plan, one line for each slice that would be refused.

    Args:
        text: The plan file's text.
        root: The repository's folder, for its files and its protected list.

    Returns:
        The problems; empty when the queue would take the plan.
    """
    patterns = diffcheck.load_patterns((root / RULES).read_text())

    def exists(path: str) -> bool:
        """Whether the repository has this file."""
        return (root / path).is_file()

    try:
        work_plan.parse_plan(text, patterns, exists)
    except ValueError as err:
        first = str(err)
    else:
        return []
    if not first.startswith("slice "):  # the file as a whole, or two slices against each other
        return [first]
    problems = []
    for number, one in enumerate(work_plan.read_object(text, ("version", "slices"))["slices"], 1):
        try:
            work_plan.check_slice(one, patterns, exists)
        except ValueError as err:
            problems.append(f"slice {number}: {err}")
    return problems


def main(argv: list[str]) -> int:
    """Check the plan file named in ``argv`` and print the result.

    Args:
        argv: The arguments, without the program's name: the plan file.

    Returns:
        0 when the plan is fine, else 1.
    """
    try:
        problems = found(Path(argv[0]).read_text(), Path.cwd())
    except (OSError, UnicodeDecodeError, IndexError):
        problems = [f"write {work_plan.PLAN_FILE} first"]
    for line in problems:
        print("change this:", line)  # noqa: T201 the planner reads it
    if not problems:
        print("the plan is fine")  # noqa: T201
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
