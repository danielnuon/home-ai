---
id: pk2-rules-copy
kind: fix
risk: R2
priority: 3
steps: 30
minutes: 30
data_class: public
depends_on: [pk1-plan-check]
allowed_paths:
  - scripts/local-coder/run.py
  - scripts/local-coder/plan_check.py
  - scripts/local-coder/work_plan.py
  - tests/aiplatform/test_pk2_rules_copy.py
  - tests/aiplatform/test_factory_contracts.py
checks:
  - python -m pytest -q tests/aiplatform/test_pk2_rules_copy.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_pk1_plan_check.py tests/aiplatform/test_pr2_helpers.py::test_every_coding_run_gets_the_helpers_and_half_the_rules tests/aiplatform/test_work_plan.py
  - ruff check scripts/local-coder/run.py scripts/local-coder/plan_check.py scripts/local-coder/work_plan.py tests/aiplatform/test_pk2_rules_copy.py tests/aiplatform/test_factory_contracts.py
  - ruff format --check scripts/local-coder/run.py scripts/local-coder/plan_check.py scripts/local-coder/work_plan.py tests/aiplatform/test_pk2_rules_copy.py tests/aiplatform/test_factory_contracts.py
  - mypy --follow-imports=silent scripts/local-coder/plan_check.py scripts/local-coder/work_plan.py
  - pydoclint scripts/local-coder/plan_check.py scripts/local-coder/work_plan.py
---
# Factory: the planner's sandbox gets the running queue's plan rules

## Goal
This is a finished edit: run the two steps below exactly as they stand, then the checks. A replay starts the planner on an old commit, which has no plan_check.py, so its check could never pass there. Now run.py copies the queue's own rules into the sandbox before the planner starts.

## Step 1: the edit
Run this in /work, once only. It prints nothing when it worked; a second run stops with an AssertionError, because the edit is already there.

```bash
cat > /tmp/edit_pk2.py <<'EDIT_END'
from pathlib import Path

CODER = Path("scripts/local-coder")


def swap(path: Path, old: str, new: str) -> None:
    """Replace the one place in ``path`` that holds ``old``."""
    text = path.read_text()
    assert text.count(old) == 1, (str(path), text.count(old), old)
    path.write_text(text.replace(old, new))


swap(
    CODER / "work_plan.py",
    '''PLAN_CHECK = f"python scripts/local-coder/plan_check.py {PLAN_FILE}"
"""The queue's own rules for a plan, run in the sandbox, so the planner hears of a mistake while it
can still fix it. The queue checks the answer again itself."""
''',
    '''RULES_DIR = "/tmp/plan_rules"
"""Where a planner's sandbox has a copy of the running queue's rules. Not the repository's own
files: a replay starts on an old commit, which has older rules or none."""
PLAN_CHECK = f"python {RULES_DIR}/plan_check.py {PLAN_FILE}"
"""The queue's own rules for a plan, run in the sandbox, so the planner hears of a mistake while it
can still fix it. The queue checks the answer again itself."""
''',
)
swap(
    CODER / "plan_check.py",
    """Run from the repository's folder as ``python scripts/local-coder/plan_check.py plan/plan.json``. The
rules are ``work_plan``'s; the queue applies them again to the finished answer, against ``main``, so
nothing that happens in the sandbox can loosen them.
\"\"\"

import sys
""",
    """``run.py`` copies this file and the two it needs into the sandbox (:func:`install_commands`), and
the planner runs the copy from the repository's folder (``work_plan.PLAN_CHECK``). The rules are
``work_plan``'s; the queue applies them again to the finished answer, against the commit the planner
started on, so nothing that happens in the sandbox can loosen them.
\"\"\"

import shlex
import sys
""",
)
swap(
    CODER / "plan_check.py",
    """RULES = "config/factory/protected_paths.txt"
""",
    '''RULES = "config/factory/protected_paths.txt"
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
''',
)
swap(CODER / "run.py", "from coach import", "import plan_check\nimport work_plan\nfrom coach import")
swap(
    CODER / "run.py",
    """    if script:
        agent.env.execute({"command": install_command(script)})
""",
    """    if work_plan.PLAN_CHECK in (meta.get("checks") or []):
        for command in plan_check.install_commands():
            agent.env.execute({"command": command})
    if script:
        agent.env.execute({"command": install_command(script)})
""",
)
swap(
    Path("tests/aiplatform/test_factory_contracts.py"),
    '"work_plan": "6111a80f659aba35"',
    '"work_plan": "0453048cd3112e08"',
)
EDIT_END
python3 /tmp/edit_pk2.py
```

## Step 2: the tests

```bash
cat > tests/aiplatform/test_pk2_rules_copy.py <<'TEST_END'
"""The plan check is the running queue's, also when the planner starts on an old commit."""

import ast
import json
import shlex
import subprocess
from argparse import Namespace
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_pr2_helpers import FakeAgent, run_mod  # noqa: F401 a fixture
from tests.aiplatform.test_work_plan import CODE, wp

CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
ARGS = Namespace(review_model="", lead=None, base_sha="b")


@pytest.mark.parametrize(
    ("stub", "code", "told"),
    [(CODE["interface"], 0, "the plan is fine"), ("x = 1", 1, "interface needs at least one")],
)
def test_the_copy_works_in_a_repository_without_the_check(
    run_mod: Any,  # noqa: F811
    tmp_path: Path,
    stub: str,
    code: int,
    told: str,
) -> None:
    """Every old commit of the replay is such a repository."""
    repo, rules = tmp_path / "repo", str(tmp_path / "rules")
    texts = {
        "config/factory/protected_paths.txt": "config/\n",
        "src/aiplatform/vault/notes.py": "text\n",
        wp.PLAN_FILE: json.dumps({"version": 1, "slices": [CODE | {"interface": stub}]}),
    }
    for path, text in texts.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    for command in run_mod.plan_check.install_commands():
        assert len(command.encode()) < 100_000  # Linux takes 131,072 bytes in one argument
        moved = rules.join(command.rsplit(wp.RULES_DIR, 1))  # the target, not the copied text
        subprocess.run(["sh", "-c", moved], check=True)
    done = subprocess.run(
        shlex.split(wp.PLAN_CHECK.replace(wp.RULES_DIR, rules)),
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (done.returncode, done.stderr) == (code, "")
    assert told in done.stdout
    for name in run_mod.plan_check.COPIED:
        assert (Path(rules) / name).read_bytes() == (CODER / name).read_bytes()


def test_every_file_the_check_imports_is_copied(run_mod: Any) -> None:  # noqa: F811
    """A new import of a neighbour would otherwise only fail in the sandbox."""
    copied = set(run_mod.plan_check.COPIED)
    for name in copied:
        for node in ast.walk(ast.parse((CODER / name).read_text())):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            names += [str(node.module)] if isinstance(node, ast.ImportFrom) else []
            assert {f"{n}.py" for n in names if (CODER / f"{n}.py").exists()} <= copied


def test_only_a_plan_gets_the_rules_and_before_it_starts(run_mod: Any) -> None:  # noqa: F811
    """The requirements step is a planner job too, without this check."""
    rules = run_mod.plan_check.install_commands()
    for checks, first in ((["true", wp.PLAN_CHECK], rules), (["true"], [])):
        agent = FakeAgent()
        run_mod.run_and_tidy(agent, "spec", {"checks": checks, "job": "plan"}, ARGS)
        script = run_mod.install_command(run_mod.checks_script(checks, []))
        assert agent.did[:-1] == [*first, script]
        assert agent.did[-1][0] == "spec"
TEST_END
```

## Read only these
- `sed -n 1,40p scripts/local-coder/plan_check.py`

## Boundaries
Only the listed paths. Don't rewrite the code or the tests in other words. No network, no new packages.

## Done when
All checks pass. Then submit at once.

Note: `scripts/local-coder/plan_check.py` is already on your base branch (from pk1-plan-check). Edit that file. Do not create a new one.
