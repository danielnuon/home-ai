"""Tell the planner, in its sandbox, what the queue would refuse in its plan.

Run from the repository's folder as ``python scripts/local-coder/plan_check.py plan/plan.json``. The
rules are ``work_plan``'s; the queue applies them again to the finished answer, against ``main``, so
nothing that happens in the sandbox can loosen them.
"""

import sys
from pathlib import Path

import diffcheck
import work_plan

RULES = "config/factory/protected_paths.txt"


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
