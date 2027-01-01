---
id: pk1-plan-check
kind: fix
risk: R2
priority: 3
steps: 30
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/work_plan.py
  - scripts/local-coder/plan_check.py
  - tests/aiplatform/test_pk1_plan_check.py
  - tests/aiplatform/test_factory_contracts.py
  - tests/aiplatform/test_df3b_architect_inputs.py
checks:
  - python -m pytest -q tests/aiplatform/test_pk1_plan_check.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_df3b_architect_inputs.py tests/aiplatform/test_work_plan.py tests/aiplatform/test_wp1a_read_plan.py tests/aiplatform/test_df3_context_budget.py tests/aiplatform/test_wp6t_plan_properties.py
  - ruff check scripts/local-coder/work_plan.py scripts/local-coder/plan_check.py tests/aiplatform/test_pk1_plan_check.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_df3b_architect_inputs.py
  - ruff format --check scripts/local-coder/work_plan.py scripts/local-coder/plan_check.py tests/aiplatform/test_pk1_plan_check.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_df3b_architect_inputs.py
  - mypy --follow-imports=silent scripts/local-coder/work_plan.py scripts/local-coder/plan_check.py
  - pydoclint scripts/local-coder/work_plan.py scripts/local-coder/plan_check.py
---
# Factory: let the planner check its plan before it submits

## Goal
This is a finished edit: run the three steps below exactly as they stand, then the checks. The first idea that reached planning failed because its sandbox only checked that plan.json exists. The queue's own rules refused the plan afterwards, twice for the same mistake. Now the sandbox runs those rules, and the brief asks for a first plan early.

## Step 1: the edit
Run this in /work, once only. It prints nothing when it worked; a second run stops with an AssertionError, because the edit is already there.

```bash
cat > /tmp/edit_pk1.py <<'EDIT_END'
from pathlib import Path

PLAN = Path("scripts/local-coder/work_plan.py")


def swap(path: Path, old: str, new: str) -> None:
    """Replace the one place in ``path`` that holds ``old``."""
    text = path.read_text()
    assert text.count(old) == 1, (str(path), text.count(old), old)
    path.write_text(text.replace(old, new))


swap(
    PLAN,
    '''"""The one file each planner task may write; neither is ever committed."""
''',
    '''"""The one file each planner task may write; neither is ever committed."""
PLAN_CHECK = f"python scripts/local-coder/plan_check.py {PLAN_FILE}"
"""The queue's own rules for a plan, run in the sandbox, so the planner hears of a mistake while it
can still fix it. The queue checks the answer again itself."""
''',
)
swap(
    PLAN,
    """    ``allowed_paths:`` and ``checks:`` with one item each: the step's file, and
    ``test -s <file>``.
""",
    """    ``allowed_paths:`` with the step's file, and ``checks:`` with ``test -s <file>`` and, for the
    plan, :data:`PLAN_CHECK`.
""",
)
swap(
    PLAN,
    """        f"  - test -s {path}",
    ]
    sections""",
    """        f"  - test -s {path}",
        *([] if first else [f"  - {PLAN_CHECK}"]),
    ]
    sections""",
)
swap(
    PLAN,
    """Find the module that should change and how its neighbours are written and tested. Prefer changing an
existing module to adding one.
""",
    """Find the module that should change and how its neighbours are written and tested. Prefer changing an
existing module to adding one. You have 40 commands. Write a complete first {PLAN_FILE} by the 15th
and run its check; then look further and improve it.
""",
)
swap(
    PLAN,
    """- `interface`: for `code`, the Python text of the new functions or classes: imports, signatures
  with types, a full docstring (what it returns for which input, and what it raises), and the body
  `raise NotImplementedError`. Otherwise "".
""",
    """- `interface`: for `code`, the Python text of the new functions or classes: imports, signatures
  with types, a full docstring (what it returns for which input, and what it raises), and the body
  `raise NotImplementedError`, also for a method: no real code and no `...`. What changes inside a
  function that exists goes in `steps`, not here. Otherwise "".
""",
)
swap(
    PLAN,
    "Check it with `python -m json.tool {PLAN_FILE}`, then submit.\"\"\"",
    "Check it with `{PLAN_CHECK}`. It prints what to change; submit once it says the plan is fine.\"\"\"",
)
swap(
    Path("tests/aiplatform/test_factory_contracts.py"),
    '"work_plan": "aeda0f7521529a43"',
    '"work_plan": "6111a80f659aba35"',
)
swap(Path("tests/aiplatform/test_df3b_architect_inputs.py"), "<= 2200", "<= 2600")
EDIT_END
python3 /tmp/edit_pk1.py
```

## Step 2: the new check
Create the new file scripts/local-coder/plan_check.py:

```bash
cat > scripts/local-coder/plan_check.py <<'CHECK_END'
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
CHECK_END
```

## Step 3: the tests

```bash
cat > tests/aiplatform/test_pk1_plan_check.py <<'TEST_END'
"""The planner can check its plan with the queue's own rules before it submits."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_work_plan import CODE, task_queue, wp

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "local-coder" / "plan_check.py"
READ = "src/aiplatform/vault/notes.py"
BAD_BODY = CODE["interface"].replace("raise NotImplementedError", "...")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small repository: the protected list and the file the good slice reads."""
    for path, text in (("config/factory/protected_paths.txt", "config/\n"), (READ, "text\n")):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
    (tmp_path / "plan").mkdir()
    return tmp_path


def check(repo: Path, plan: Any) -> tuple[int, list[str]]:
    """Run the check as the sandbox does; text is written as it stands, the rest as JSON."""
    if plan is not None:
        text = plan if isinstance(plan, str) else json.dumps(plan)
        (repo / wp.PLAN_FILE).write_text(text)
    done = subprocess.run(
        [sys.executable, str(SCRIPT), wp.PLAN_FILE],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.stderr == ""
    return done.returncode, done.stdout.splitlines()


def slices(*changes: dict[str, Any]) -> dict[str, Any]:
    """A plan with one slice for each set of changes to a good one."""
    return {"version": 1, "slices": [CODE | change for change in changes]}


def test_a_good_plan_passes(repo: Path) -> None:
    """Nothing to change, and the exit code says so to the checks script."""
    assert check(repo, slices({})) == (0, ["the plan is fine"])


def test_every_bad_slice_is_named_at_once(repo: Path) -> None:
    """A body of three dots is what the first idea's plan was refused for, twice."""
    plan = slices({"interface": BAD_BODY}, {}, {"file": "config/rules.py"})
    code, told = check(repo, plan)
    assert code == 1
    assert told == [
        "change this: slice 1: each function needs a docstring and only raise NotImplementedError",
        "change this: slice 3: the path must be a .py file under src/",
    ]


def test_protected_and_existing_files_are_refused(repo: Path) -> None:
    """The check looks at the repository it runs in."""
    rules = repo / "config/factory/protected_paths.txt"
    rules.write_text(CODE["file"] + "\n")
    assert "protected, plan it without this file" in check(repo, slices({}))[1][0]
    rules.write_text("config/\n")
    (repo / CODE["test_file"]).parent.mkdir(parents=True)
    (repo / CODE["test_file"]).write_text("")
    assert check(repo, slices({})) == (1, ["change this: slice 1: the test file must be new"])


@pytest.mark.parametrize(
    ("plan", "told"),
    [
        (None, "write plan/plan.json first"),
        ("{", "not JSON: line 1"),
        ({"version": 1, "slices": []}, "slices must be a list of 1 to 4"),
        (slices({}, {}), "two slices name the same test file"),
    ],
)
def test_problems_of_the_whole_file(repo: Path, plan: Any, told: str) -> None:
    """One line, never a traceback."""
    assert check(repo, plan) == (1, ["change this: " + told])


def test_only_the_plan_step_runs_the_check() -> None:
    """The task's checks script runs it, and the brief names it."""
    plan = wp.planner_spec("idea-1", "plan", [("R", "x")])
    assert task_queue.parse_front(plan)["checks"] == [f"test -s {wp.PLAN_FILE}", wp.PLAN_CHECK]
    assert f"Check it with `{wp.PLAN_CHECK}`" in plan
    first = task_queue.parse_front(wp.planner_spec("idea-1", "requirements", [("R", "x")]))
    assert first["checks"] == [f"test -s {wp.REQUIREMENTS_FILE}"]
TEST_END
```

## Read only these
- `cat scripts/local-coder/plan_check.py`

## Boundaries
Only the listed paths. Don't rewrite the code or the tests in other words. No network, no new packages.

## Done when
All checks pass. Then submit at once.
