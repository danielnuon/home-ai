---
id: ms8-sandbox-kills
kind: feature
risk: R1
priority: 0
steps: 30
minutes: 25
data_class: public
allowed_paths:
  - scripts/local-coder/run.py
  - scripts/local-coder/task_queue.py
  - scripts/local-coder/sandbox_kills.py
  - tests/aiplatform/test_ms8_sandbox_kills.py
tests:
  - tests/aiplatform/test_ms8_sandbox_kills.py
checks:
  - python -c "import hashlib as h, pathlib as p; assert h.sha256(p.Path('scripts/local-coder/sandbox_kills.py').read_bytes()).hexdigest() == 'faceddc41bbe76ccefef8f261dd52a056e522dbb1f00ec14845e1b26eda14572', 'not an exact copy'"
  - python -c "import hashlib as h, pathlib as p; assert h.sha256(p.Path('tests/aiplatform/test_ms8_sandbox_kills.py').read_bytes()).hexdigest() == '3527b78f2cf49bd8e0e904549cddab6e04cd699772ff2107fd8bb53ca3faad40', 'not an exact copy'"
  - python -m pytest -q tests/aiplatform/test_ms8_sandbox_kills.py tests/aiplatform/test_queue_attempt_usage.py tests/aiplatform/test_queue_invalid_usage.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_sb2c_host_git_dir.py
  - ruff check scripts/local-coder/run.py scripts/local-coder/task_queue.py scripts/local-coder/sandbox_kills.py tests/aiplatform/test_ms8_sandbox_kills.py
  - ruff format --check scripts/local-coder/run.py scripts/local-coder/task_queue.py scripts/local-coder/sandbox_kills.py tests/aiplatform/test_ms8_sandbox_kills.py
  - mypy --follow-imports=silent scripts/local-coder/sandbox_kills.py scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/sandbox_kills.py
---
# Record sandboxes that ran out of memory (finished edit)

Adding build agents may not make sandboxes run out of memory (ADR-0002), and nothing records it. Each attempt now writes `oom_kills` and `exit_137` to `metrics.jsonl`.

This is finished and tested: copy it exactly. Do three things, each in its own command, then run the checks and submit. The first checks compare the new files byte for byte, so change nothing in them. If one fails, write that file again.

## 1. Create `scripts/local-coder/sandbox_kills.py`

```bash
cat > scripts/local-coder/sandbox_kills.py <<'PYEOF'
"""Whether a coding sandbox ran out of memory, per attempt (ADR-0002).

Adding build agents may not make sandboxes run out of memory. The kernel kills one process, often
a test run inside a longer command, so the command's own exit code can hide it. The sandbox's
memory group counts every kill, and ``run.py`` reads that count just before it removes the
sandbox. Exit code 137 is counted as well, because it still shows a kill when the whole container
went with it and there is nothing left to read.

Standard library only, so the queue and the tests can import it without mini-swe-agent.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable, Mapping
from typing import Any

EVENTS = "/sys/fs/cgroup/memory.events"
"""The sandbox's own memory group, as the container sees it; it can't write there."""

KILLED = 137
"""The exit code of a process ended by signal 9, which is how the kernel frees memory."""

_OOM_KILL = re.compile(r"oom_kill (\d{1,9})", re.ASCII)


def oom_kills(container: str | None, run: Callable[..., Any] = subprocess.run) -> int | None:
    """How many processes in ``container`` the kernel killed for memory. Never raises.

    Args:
        container: The container's id; None when it never started.
        run: Runs a command, as ``subprocess.run`` does.

    Returns:
        The count, or None when it can't be read, such as after the container itself was killed.
    """
    if not container:
        return None
    command = ["docker", "exec", container, "cat", EVENTS]
    try:
        done = run(command, capture_output=True, text=True, errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    for line in done.stdout.splitlines():
        found = _OOM_KILL.fullmatch(line)
        if found:
            return int(found.group(1))
    return None


def killed(outputs: Iterable[Mapping[str, Any]]) -> int:
    """How many of a step's commands ended with exit code 137.

    Args:
        outputs: The commands' results, each with its ``returncode``.

    Returns:
        The count.
    """
    return sum(output.get("returncode") == KILLED for output in outputs)


def metrics_fields(outcome: Mapping[str, Any]) -> dict[str, int | None]:
    """The attempt's two memory numbers for ``metrics.jsonl``.

    Args:
        outcome: The attempt's outcome, with what ``run.py`` returned as ``sandbox``.

    Returns:
        ``oom_kills`` and ``exit_137``; None for a number that is missing or not a count. A
        check that the queue ran itself and that ended with 137 adds one to ``exit_137``.
    """
    sandbox = outcome.get("sandbox")
    found: dict[str, int | None] = {}
    for key in ("oom_kills", "exit_137"):
        value = sandbox.get(key) if isinstance(sandbox, Mapping) else None
        found[key] = value if type(value) is int and value >= 0 else None
    if str(outcome.get("note", "")).endswith(f"(exit {KILLED})"):
        found["exit_137"] = (found["exit_137"] or 0) + 1
    return found
PYEOF
```

## 2. Create `tests/aiplatform/test_ms8_sandbox_kills.py`

```bash
cat > tests/aiplatform/test_ms8_sandbox_kills.py <<'PYEOF'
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
PYEOF
```

## 3. Change the existing files with this script

Run it once. It stops without writing a file if a part is not found exactly once.

```bash
python - <<'PYEOF'
import pathlib


def swap(path, pairs):
    file = pathlib.Path(path)
    text = file.read_text()
    for old, new in pairs:
        assert text.count(old) == 1, (path, old)
        text = text.replace(old, new)
    file.write_text(text)


swap("scripts/local-coder/run.py", [
(r'''from review_diff import write_change
''', r'''from review_diff import write_change
from sandbox_kills import killed, oom_kills
'''),
(r'''        self.model_log = model_log
''', r'''        self.model_log = model_log
        self.exit_137 = 0
'''),
(r'''        finally:  # a command that times out or fails to run is still on the timeline
''', r'''        finally:  # a command that times out or fails to run is still on the timeline
            self.exit_137 += killed(outputs)
'''),
(r'''    finally:
''', r'''    finally:
        kills = oom_kills(env.container_id)  # the count goes away with the container
'''),
(r'''        "usage": usage_for_run(task_dir / "model-server.log"),
''', r'''        "usage": usage_for_run(task_dir / "model-server.log"),
        "sandbox": {"oom_kills": kills, "exit_137": agent.exit_137},
'''),
])

swap("scripts/local-coder/task_queue.py", [
(r'''import run_export
''', r'''import run_export
import sandbox_kills
'''),
(r'''            **self._usage_fields(outcome),
''', r'''            **self._usage_fields(outcome),
            **sandbox_kills.metrics_fields(outcome),
'''),
(r'''            for k in ("exit_status", "steps", "minutes", "task_dir", "model", "usage")
''', r'''            for k in ("exit_status", "steps", "minutes", "task_dir", "model", "usage", "sandbox")
'''),
(r'''    keys = ("exit_status", "steps", "minutes", "task_dir", "model", "usage")
''', r'''    keys = ("exit_status", "steps", "minutes", "task_dir", "model", "usage", "sandbox")
'''),
])
PYEOF
```

## Read only these
- `grep -n "sandbox\|usage" scripts/local-coder/run.py`

## Boundaries
Only the listed paths, and no other change to them. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages.

## Done when
All checks pass.
