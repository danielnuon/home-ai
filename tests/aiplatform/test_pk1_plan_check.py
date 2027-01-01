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
