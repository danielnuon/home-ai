"""Tests for counting sandboxes that ran out of memory (ms8)."""

import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.aiplatform.test_local_queue_metrics import queue_with
from tests.aiplatform.test_sb2c_host_git_dir import run_mod  # noqa: F401 (a fixture)

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
sandbox_kills = importlib.import_module("sandbox_kills")

EVENTS = "low 0\nhigh 0\nmax 12\noom 3\noom_kill 2\noom_group_kill 0\n"


RESULT = {
    "exit_status": "Submitted",
    "steps": 5,
    "minutes": 1.5,
    "task_dir": "no-such-folder",
    "model": "m/one",
    "usage": {"calls": 2},
    "sandbox": {"oom_kills": 4, "exit_137": 1},
}
"""What ``run.py`` returns, as far as the queue keeps it."""


def docker(stdout: str = "", code: int = 0, calls: list[Any] | None = None) -> Any:
    """A stand-in for ``subprocess.run`` that notes the command and gives one answer."""

    def run(command: list[str], **options: Any) -> Any:
        if calls is not None:
            calls.append((command, options))
        return subprocess.CompletedProcess(command, code, stdout, "")

    return run


def test_the_count_comes_from_the_sandboxs_memory_group() -> None:
    """``oom_kill`` is read, not its neighbours, with one bounded docker call."""
    calls: list[Any] = []
    assert sandbox_kills.oom_kills("abc", docker(EVENTS, calls=calls)) == 2
    command = ["docker", "exec", "abc", "cat", "/sys/fs/cgroup/memory.events"]
    options = {"capture_output": True, "text": True, "errors": "replace", "timeout": 20}
    assert calls == [(command, options)]
    assert sandbox_kills.oom_kills("abc", docker("oom_kill 0\n")) == 0


@pytest.mark.parametrize(
    "text", ["", "oom 3\n", "oom_kill \n", "oom_kill x\n", "oom_kill -1\n", "xoom_kill 2\n",
             "oom_kill 2 3\n", "oom_kill 1234567890\n", "oom_kill \u0662\n"]
)  # fmt: skip
def test_odd_text_gives_none(text: str) -> None:
    """Anything but the kernel's own form is no count."""
    assert sandbox_kills.oom_kills("abc", docker(text)) is None


def test_no_answer_gives_none() -> None:
    """No container, a container that is gone, and docker failing or hanging: never an error."""
    assert sandbox_kills.oom_kills(None, docker(EVENTS)) is None
    assert sandbox_kills.oom_kills("abc", docker(EVENTS, code=1)) is None
    for error in (OSError("x"), subprocess.TimeoutExpired("docker", 20)):

        def run(*_: Any, error: Exception = error, **__: Any) -> Any:
            raise error

        assert sandbox_kills.oom_kills("abc", run) is None


def test_killed_counts_only_137() -> None:
    """Other failures, a timeout (-1) and an output without a code don't count."""
    outputs: list[dict[str, Any]] = [{"returncode": c} for c in (0, 137, 1, -1, 137, 136, 138)]
    assert sandbox_kills.killed([*outputs, {}]) == 2
    assert sandbox_kills.killed([]) == 0


@pytest.mark.parametrize(
    ("outcome", "want"),
    [
        ({"sandbox": {"oom_kills": 2, "exit_137": 1}}, (2, 1)),
        ({"sandbox": {"oom_kills": 0, "exit_137": 0}, "note": "3 checks passed"}, (0, 0)),
        ({"sandbox": {"oom_kills": None, "exit_137": 1}}, (None, 1)),
        ({"sandbox": {"oom_kills": True, "exit_137": -1}}, (None, None)),
        ({"sandbox": "text"}, (None, None)),
        ({}, (None, None)),
        ({"note": "check failed: pytest (exit 137)"}, (None, 1)),
        ({"sandbox": {"exit_137": 2}, "note": "check failed: pytest (exit 137)"}, (None, 3)),
        ({"note": "check failed: pytest (exit 1)"}, (None, None)),
        ({"note": "check failed: pytest (step 137)"}, (None, None)),
    ],
)
def test_metrics_fields(outcome: dict[str, Any], want: tuple[int | None, int | None]) -> None:
    """Only real counts pass, and a check the queue ran itself adds to ``exit_137``."""
    found = sandbox_kills.metrics_fields(outcome)
    assert (found["oom_kills"], found["exit_137"]) == want
    assert len(found) == 2


@pytest.mark.parametrize("status", ["Submitted", "LimitsExceeded"])
def test_the_queue_writes_both_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    """What ``run.py`` returns reaches metrics.jsonl, when the agent submits and when not."""
    tq = importlib.import_module("task_queue")
    q = queue_with(tmp_path, demo="---\nid: demo\n---\n# A task\n\nBody.\n")
    task = q.claim(q.load("demo"))
    task["baseline_ok"] = True
    result = RESULT | {"exit_status": status}
    monkeypatch.setattr(tq, "sh", lambda *_a, **_k: 0)
    monkeypatch.setattr(tq, "run_agent", lambda *_a, **_k: (result, ""))
    outcome = tq.execute(task, "origin/main", q)
    assert {key: outcome[key] for key in result} == result
    q.finish(task, outcome)
    line = json.loads((q.root / "metrics.jsonl").read_text())
    assert (line["exit_status"], line["oom_kills"], line["exit_137"]) == (status, 4, 1)


def test_a_review_attempt_keeps_the_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    """The reviewer runs in the same sandbox, so its attempt records them too."""
    tq = importlib.import_module("task_queue")
    monkeypatch.setattr(tq, "run_agent", lambda *_a, **_k: (RESULT, ""))
    names = ("reviews", "review_sha", "review_model", "review_base")
    brief: dict[str, Any] = {}
    with pytest.raises(tq.AttemptFailed, match="left no patch"):
        tq.review_attempt(dict.fromkeys(names, "x") | {"data_class": "public"}, None, None, brief)
    assert brief == RESULT


def test_the_agent_counts_killed_commands(run_mod: Any) -> None:  # noqa: F811
    """Each step adds its killed commands, also a step that ends with an error."""
    codes = iter([137, 0, 137])

    def execute(_action: dict[str, Any]) -> dict[str, Any]:
        code = next(codes, None)
        if code is None:
            raise RuntimeError("the sandbox is gone")
        return {"returncode": code}

    agent = run_mod.TimelineAgent.__new__(run_mod.TimelineAgent)
    agent.exit_137, agent.n_calls, agent.model_log = 0, 1, Path("no-such-log")
    agent.env = SimpleNamespace(execute=execute)
    agent.timeline = SimpleNamespace(step=lambda *_a, **_k: None)
    agent.model = SimpleNamespace(format_observation_messages=lambda *_a: [])
    agent.get_template_vars = dict
    agent.add_messages = lambda *_a: []
    agent.execute_actions({"extra": {"actions": [{}, {}]}})
    assert agent.exit_137 == 1
    with pytest.raises(RuntimeError):
        agent.execute_actions({"extra": {"actions": [{}, {}]}})
    assert agent.exit_137 == 2


def test_run_reads_the_count_before_the_container_goes() -> None:
    """In ``run.py`` the cleanup follows the reading, and the result carries both numbers."""
    text = (_HERE / "run.py").read_text()
    main = text[text.index("def main()") :]
    assert main.count("oom_kills(env.container_id)") == main.count("env.cleanup()") == 1
    assert main.index("oom_kills(env.container_id)") < main.index("env.cleanup()")
    assert '"sandbox": {"oom_kills": kills, "exit_137": agent.exit_137},' in main
    assert "        self.exit_137 = 0\n" in text
