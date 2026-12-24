"""Tests for the pass-rate fixes: sampling, misplaced tool calls, the tidy pass and the count."""

import datetime
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_local_coder_shim import FakeWorker, ws

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
BODY = {"messages": [{"role": "user", "content": "hi"}]}
CALL = (
    "<tool_call>\n<function=bash>\n<parameter=command>\ngrep -n x a.py\n</parameter>\n"
    "</function>\n</tool_call>"
)


def _module(name: str) -> Any:
    """A script of the local coder, loaded from its file."""
    sys.path.insert(0, str(LOCAL_CODER))
    spec = importlib.util.spec_from_file_location(f"pr1_{name}", LOCAL_CODER / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _command(reply: dict[str, Any]) -> str | None:
    """The bash command of a completion, or None when it calls no tool."""
    calls = reply["choices"][0]["message"].get("tool_calls")
    if not calls:
        return None
    assert calls[0]["function"]["name"] == "bash"
    return json.loads(calls[0]["function"]["arguments"])["command"]


def test_each_coding_call_gets_its_own_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Seed 0 would mean the likeliest token every time, so the lowest draw is still 1."""
    draws = iter([0, 41])
    monkeypatch.setattr(ws.secrets, "randbelow", lambda _limit: next(draws))
    worker = FakeWorker([("Done.", False, 0)])
    shim = ws.Shim(worker, "k" * 40)
    shim.complete(BODY)
    shim.complete(BODY)
    assert [call.seed for call in worker.calls] == [1, 42]


def test_reviews_keep_the_likeliest_token() -> None:
    """The reviewer's verdicts are being compared, so its sampling stays as it was."""
    worker = FakeWorker([("Done.", False, 0)])
    ws.Shim(worker, "k" * 40, "some/reviewer").complete(BODY)
    assert worker.calls[0].seed == 0


def test_a_call_that_ends_the_thinking_is_run() -> None:
    """An empty answer after a complete call in the thinking costs no retry."""
    worker = FakeWorker([(f"I'll look.\n{CALL}\n", True, 0)])
    assert _command(ws.Shim(worker, "k" * 40).complete(BODY)) == "grep -n x a.py"
    assert len(worker.calls) == 1


@pytest.mark.parametrize(
    ("text", "thinking"),
    [
        pytest.param("", f"{CALL}\nNo, that is wrong. Read the test first.", id="considered"),
        pytest.param("", CALL.split("</parameter>")[0], id="cut off"),
        pytest.param("All done.", CALL, id="answered"),
        pytest.param("Then I ran `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.", "", id="mention"),
    ],
)
def test_nothing_else_becomes_a_call(text: str, thinking: str) -> None:
    """A call the model dropped, never finished or only talked about is not run."""
    assert ws.recovered(text, thinking) == text


@pytest.mark.parametrize(
    "tail",
    [
        "",
        "\n```",
        "\n</parameter>\n</function>\n</tool_call>",
        "\n```\n\nThat's all.",
        "\nFirst I must fix the test.",
    ],
)
def test_a_finish_command_in_plain_text_is_run(tail: str) -> None:
    """The closing summary counts as handing in, whatever markup trails it."""
    finish = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT && cat <<'EOF'\nChecks pass.\nEOF"
    worker = FakeWorker([(f"All checks pass.\n\n{finish}{tail}", False, 0)])
    assert _command(ws.Shim(worker, "k" * 40).complete(BODY)) == finish


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("&& cat <<'EOF'\nChecks pass.\n```", "&& cat <<'EOF'\nChecks pass."),
        ("&& echo done\nThat's all.", "&& echo done"),
    ],
)
def test_a_finish_command_without_a_closed_heredoc(text: str, want: str) -> None:
    """An unclosed summary runs to its end; a one-line command is only its line."""
    finish = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT "
    assert json.loads(ws.recovered(finish + text, ""))["arguments"]["command"] == finish + want


def test_tidy_sorts_and_formats_only_allowed_python(tmp_path: Path) -> None:
    """Imports are sorted and code formatted; an unused import and other files stay."""
    tidy = _module("tidy")
    assert tidy.tidy_command(["docs/a.md", "src/"]) == ""
    messy = "import sys\nimport json\nx = {  'a':1 }\nprint(sys, x)\n"
    for name in ("a b.py", "other.py"):
        (tmp_path / name).write_text(messy)
    command = tidy.tidy_command(["a b.py", "missing.py", "notes.md"])
    env = {"PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin", "HOME": str(tmp_path)}
    (tmp_path / "ruff.toml").write_text('[lint]\nselect = ["F", "I"]\n')
    done = subprocess.run(["sh", "-c", command], cwd=tmp_path, env=env, check=False)
    assert done.returncode == 0
    want = 'import json\nimport sys\n\nx = {"a": 1}\nprint(sys, x)\n'
    assert (tmp_path / "a b.py").read_text() == want
    assert (tmp_path / "other.py").read_text() == messy
    assert not (tmp_path / "missing.py").exists()


def test_runs_that_never_started_are_not_failures(tmp_path: Path) -> None:
    """A broken sandbox or spec check doesn't lower the pass rate; a failed run does."""
    tq = _module("task_queue")
    notes = [*tq.NEVER_RAN, "agent ended LimitsExceeded", "check failed: pytest (exit 1)"]
    events = tmp_path / "events.jsonl"
    lines = [
        {"time": "2026-01-02T10:05:00+00:00", "id": f"t{i}", "event": "blocked", "note": note}
        for i, note in enumerate(notes)
    ]
    events.write_text("".join(json.dumps(line) + "\n" for line in lines))
    at = datetime.datetime(2026, 1, 2, 10, 30, tzinfo=datetime.UTC)
    assert tq.hourly_activity(events, at)[-1]["failed"] == 2
