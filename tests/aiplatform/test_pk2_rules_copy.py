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
