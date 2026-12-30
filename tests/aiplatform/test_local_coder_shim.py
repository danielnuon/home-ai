"""Tests for the local coder worker shim."""

import importlib.util
import json
import threading
import urllib.request
from pathlib import Path
from typing import Any

import pytest

# ruff: noqa: E402
_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "worker_shim.py"
_SPEC = importlib.util.spec_from_file_location("worker_shim", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ws = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ws)

from aiplatform.inference.engine import Token
from aiplatform.inference.families import Family
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.worker import Priority


def record(stop_reason: str = "finished") -> CallRecord:
    """One ledger record with fixed counts."""
    return CallRecord(
        time="2026-12-04T00:00:00+00:00",
        model="m",
        family="CODE",
        role="local-coder",
        task_id=None,
        prompt_tokens=10,
        cached_tokens=0,
        prefill_tokens=10,
        reasoning_tokens=1,
        answer_tokens=5,
        prefill_ms=1.0,
        decode_ms=1.0,
        queue_wait_ms=0.0,
        streams=1,
        stop_reason=stop_reason,
        pool_mode="L",
    )


class FakeWorker:
    """Feeds scripted tokens to the call and returns one record."""

    def __init__(self, script: list[tuple[str, bool, int]], stop: str = "finished") -> None:
        """Store the script."""
        self.script = script
        self.stop = stop
        self.call: Any = None
        self.calls: list[Any] = []

    def run(self, call: Any) -> list[CallRecord]:
        """Execute the script and return a record."""
        self.call = call
        self.calls.append(call)
        for text, reasoning, attempt in self.script:
            call.on_token(Token(text, reasoning=reasoning), attempt)
        return [record(self.stop)]


class CapThenAnswer(FakeWorker):
    """Thinks to the cap with no answer, then answers once thinking is off."""

    def run(self, call: Any) -> list[CallRecord]:
        """Reasoning only while thinking is on; an answer otherwise."""
        self.calls.append(call)
        if call.think:
            call.on_token(Token("hmm", reasoning=True), 0)
            return [record("cap")]
        call.on_token(Token("Answer.", reasoning=False), 0)
        return [record()]


# --- Tests 1-3: to_call ---


def test_to_call_tool_arguments_decoded():
    """to_call with an assistant message whose tool call has arguments gives the parsed object."""
    body = {
        "messages": [
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "bash", "arguments": '{"command": "ls"}'},
                    }
                ],
            }
        ],
    }
    call = ws.to_call(body)
    msg = call.messages[0]
    assert msg["tool_calls"][0]["function"]["arguments"] == {"command": "ls"}


def test_to_call_content_none_and_defaults():
    """to_call turns content None into empty string and sets family, priority, think, role."""
    body = {"messages": [{"role": "user", "content": None}]}
    call = ws.to_call(body)
    assert call.messages[0]["content"] == ""
    assert call.family == Family.CODE
    assert call.priority == Priority.BATCH
    assert call.think is True
    assert call.role == "local-coder"


def test_to_call_uses_one_cache_key_per_run():
    """Every call of a run shares the run's own task id, so parallel runs keep separate caches."""
    body = {"messages": [{"role": "user", "content": "hi"}]}
    first, second = ws.to_call(body), ws.to_call(body)
    assert first.task_id == second.task_id == ws.RUN_ID
    assert ws.RUN_ID.startswith("local-coder-") and ws.RUN_ID != "local-coder"


@pytest.mark.parametrize(
    "messages",
    [
        pytest.param(None, id="missing"),
        pytest.param(["text"], id="not_objects"),
    ],
)
def test_to_call_raises_value_error(messages):
    """to_call raises ValueError when messages is missing or not a list of objects."""
    body = {"messages": messages}
    with pytest.raises(ValueError):
        ws.to_call(body)


# --- Tests 4-8: to_completion and Shim.complete ---


def test_to_completion_tool_call():
    """to_completion on a tool-call reply gives tool_calls with finish_reason tool_calls."""
    text = (
        'Looking.\n<tool_call>{"name": "bash", "arguments": {"command": "pytest -q"}}</tool_call>'
    )
    completion = ws.to_completion(text, [record()], "test-model")
    choice = completion["choices"][0]
    assert choice["finish_reason"] == "tool_calls"
    msg = choice["message"]
    assert msg["content"] == "Looking."
    assert len(msg["tool_calls"]) == 1
    tc = msg["tool_calls"][0]
    assert tc["id"].startswith("call_")
    assert tc["function"]["name"] == "bash"
    assert json.loads(tc["function"]["arguments"]) == {"command": "pytest -q"}


def test_to_completion_plain_text():
    """to_completion on plain text gives stop finish_reason and no tool_calls."""
    completion = ws.to_completion("All done.", [record()], "test-model")
    choice = completion["choices"][0]
    assert choice["finish_reason"] == "stop"
    assert choice["message"]["content"] == "All done."
    assert "tool_calls" not in choice["message"]


def test_to_completion_plain_text_cap():
    """to_completion with record('cap') gives length finish_reason."""
    completion = ws.to_completion("All done.", [record("cap")], "test-model")
    assert completion["choices"][0]["finish_reason"] == "length"


def test_to_completion_usage():
    """to_completion usage has prompt_tokens 10, completion_tokens 6, total_tokens 16."""
    completion = ws.to_completion("All done.", [record()], "test-model")
    usage = completion["usage"]
    assert usage["prompt_tokens"] == 10
    assert usage["completion_tokens"] == 6
    assert usage["total_tokens"] == 16


def test_shim_complete_no_reasoning():
    """Shim.complete leaves reasoning tokens out of the content."""
    key = "k" * 40
    shim = ws.Shim(FakeWorker([("thinking", True, 0), ("All done.", False, 0)]), key)
    body = {"messages": [{"role": "user", "content": "hi"}]}
    completion = shim.complete(body)
    assert completion["choices"][0]["message"]["content"] == "All done."


def test_shim_returns_thinking_apart_for_the_timeline():
    """The thinking comes back as reasoning_content, never in the content (decision 257)."""
    shim = ws.Shim(FakeWorker([("check the stub", True, 0), ("All done.", False, 0)]), "k" * 40)
    message = shim.complete({"messages": [{"role": "user", "content": "hi"}]})["choices"][0][
        "message"
    ]
    assert message["content"] == "All done."
    assert message["reasoning_content"] == "check the stub"
    plain = ws.Shim(FakeWorker([("All done.", False, 0)]), "k" * 40)
    reply = plain.complete({"messages": [{"role": "user", "content": "hi"}]})
    assert "reasoning_content" not in reply["choices"][0]["message"]


def test_earlier_thinking_is_not_sent_back_to_the_model():
    """An assistant turn's reasoning_content is dropped before the worker sees the prompt."""
    call = ws.to_call(
        {
            "messages": [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "ok", "reasoning_content": "long thoughts"},
            ]
        }
    )
    assert all("reasoning_content" not in m for m in call.messages)


def test_shim_complete_last_attempt():
    """Shim.complete keeps only the last attempt's words."""
    key = "k" * 40
    shim = ws.Shim(FakeWorker([("first", False, 0), ("second", False, 1)]), key)
    body = {"messages": [{"role": "user", "content": "hi"}]}
    completion = shim.complete(body)
    assert completion["choices"][0]["message"]["content"] == "second"


def test_shim_retries_without_thinking_when_the_cap_leaves_no_answer():
    """A reply that is all thinking, cut at the cap, is asked again once with thinking off."""
    worker = CapThenAnswer([])
    shim = ws.Shim(worker, "k" * 40)
    completion = shim.complete({"messages": [{"role": "user", "content": "hi"}]})
    assert completion["choices"][0]["message"]["content"] == "Answer."
    assert [c.think for c in worker.calls] == [True, False]
    assert worker.calls[1].reasoning_budget is None
    assert worker.calls[1].task_id == worker.calls[0].task_id


def test_shim_retries_only_an_empty_reply():
    """An answer is never retried; an empty reply gets one retry without thinking."""
    capped = FakeWorker([("thinking", True, 0), ("Done.", False, 0)], stop="cap")
    ws.Shim(capped, "k" * 40).complete({"messages": [{"role": "user", "content": "hi"}]})
    finished = FakeWorker([("thinking", True, 0)])
    ws.Shim(finished, "k" * 40).complete({"messages": [{"role": "user", "content": "hi"}]})
    assert len(capped.calls) == 1
    assert [c.think for c in finished.calls] == [True, False]


# --- Tests 9-10: authorized and HTTP ---


@pytest.mark.parametrize(
    "header,expected",
    [
        pytest.param(f"Bearer {'k' * 40}", True, id="correct"),
        pytest.param(None, False, id="none"),
        pytest.param("", False, id="empty"),
        pytest.param("Bearer wrong", False, id="wrong_bearer"),
        pytest.param("k" * 40, False, id="bare_key"),
    ],
)
def test_shim_authorized(header, expected):
    """Shim.authorized is true for Bearer key, false for other values."""
    key = "k" * 40
    shim = ws.Shim(FakeWorker([]), key)
    assert shim.authorized(header) is expected


def test_http_server():
    """Over real loopback HTTP: GET /v1/models and POST /v1/chat/completions work."""
    key = "k" * 40
    reply = 'Looking.\n<tool_call>{"name": "bash", "arguments": {"command": "ls"}}</tool_call>'
    shim = ws.Shim(FakeWorker([(reply, False, 0)]), key)
    server = ws._Server(0, shim)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    try:
        # GET /v1/models without header -> 401
        req = urllib.request.Request(f"{base}/v1/models")
        try:
            urllib.request.urlopen(req)
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
        else:
            raise AssertionError("expected 401")

        # GET /v1/models with header -> 200
        req = urllib.request.Request(f"{base}/v1/models")
        req.add_header("Authorization", f"Bearer {key}")
        resp = urllib.request.urlopen(req)
        assert resp.status == 200

        # POST /v1/chat/completions with header and valid body -> 200 with tool call
        body = json.dumps(
            {
                "messages": [{"role": "user", "content": "hi"}],
                "model": "test",
            }
        ).encode()
        req = urllib.request.Request(f"{base}/v1/chat/completions", data=body)
        req.add_header("Authorization", f"Bearer {key}")
        req.add_header("Content-Type", "application/json")
        resp = urllib.request.urlopen(req)
        assert resp.status == 200
        data = json.loads(resp.read())
        assert data["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "bash"

        # POST with stream: true -> 400
        body_stream = json.dumps(
            {
                "messages": [{"role": "user", "content": "hi"}],
                "model": "test",
                "stream": True,
            }
        ).encode()
        req = urllib.request.Request(f"{base}/v1/chat/completions", data=body_stream)
        req.add_header("Authorization", f"Bearer {key}")
        req.add_header("Content-Type", "application/json")
        try:
            urllib.request.urlopen(req)
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
        else:
            raise AssertionError("expected 400")
    finally:
        server.shutdown()


def test_usage_counts_every_attempt_and_the_cache() -> None:
    """A capped first attempt's thinking stays in the totals; the prompt is counted once."""
    first = record("cap")
    first.reasoning_tokens, first.answer_tokens = 6000, 0
    second = record()
    second.cached_tokens = 8
    usage = ws.to_completion("Answer.", [first, second], "m")["usage"]
    assert usage["prompt_tokens"] == 10
    assert usage["completion_tokens"] == 6000 + 6
    assert usage["total_tokens"] == 10 + 6006
    assert usage["prompt_tokens_details"] == {"cached_tokens": 8}
    assert usage["completion_tokens_details"] == {"reasoning_tokens": 6001}


def test_shim_logs_one_line_per_worker_call(capsys: pytest.CaptureFixture[str]) -> None:
    """Each worker call, a retry too, leaves a line with its cache and speed figures."""
    ws.Shim(CapThenAnswer([]), "k" * 40).complete({"messages": [{"role": "user", "content": "q"}]})
    lines = [line for line in capsys.readouterr().err.splitlines() if "shim: call" in line]
    assert len(lines) == 2
    assert "prompt 10 cached 0 prefill 10 in 1 ms" in lines[0] and "stop cap" in lines[0]
    assert "stop finished" in lines[1]


def test_reasoning_budget_defaults_to_6000() -> None:
    """The budget that halves a capped call's cost (R-65); the environment can still set it."""
    assert ws.REASONING_BUDGET == 6000
    assert ws.to_call({"messages": [{"role": "user", "content": "q"}]}).reasoning_budget == 6000


def test_a_quick_run_thinks_half_as_long_and_keeps_the_end_of_the_thought() -> None:
    """The capped thought goes to the answer; a review never runs quick."""
    worker = CapThenAnswer([])
    shim = ws.Shim(worker, "k", quick=True)
    body = {"messages": [{"role": "user", "content": "Do it."}]}
    for _ in range(4):
        shim.complete(body)
    assert [c.think for c in worker.calls] == [True, False] * 4
    first, second = worker.calls[:2]
    assert first.reasoning_budget == ws.QUICK_BUDGET
    assert first.messages[-1]["content"] == "Do it."
    asked = second.messages[-1]["content"]
    assert asked.startswith("Do it.\n\n<your_notes>\nhmm\n</your_notes>\n")
    assert first.seed == second.seed != 0
    review = ws.Shim(CapThenAnswer([]), "k", "m", quick=True)
    assert review._next_call(body).reasoning_budget == ws.REVIEW_REASONING


def test_a_usual_run_asks_again_with_the_same_messages() -> None:
    """The two halves differ only where they should."""
    worker = CapThenAnswer([])
    ws.Shim(worker, "k").complete({"messages": [{"role": "user", "content": "Do it."}]})
    assert worker.calls[0].messages == worker.calls[1].messages
    assert worker.calls[0].reasoning_budget == ws.REASONING_BUDGET


def test_only_the_end_of_a_long_thought_is_passed_on() -> None:
    """Earlier messages stay as they were, so the model's cache still fits."""
    sent = ({"role": "user", "content": "T"}, {"role": "tool", "content": "out"})
    asked = ws.decide_now(sent, "START" + "@" * ws.THOUGHT_TAIL)
    assert asked[0] is sent[0]
    assert "START" not in asked[1]["content"]
    assert asked[1]["content"].count("@") == ws.THOUGHT_TAIL
    assert sent[1]["content"] == "out"
    assert ws.decide_now(sent, "  ") == sent
    assert ws.decide_now((), "t") == ()


@pytest.mark.parametrize("flags", [["--quick"], []])
def test_the_command_line_sets_the_length_of_the_thinking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str]
) -> None:
    """``run.py`` passes the switch as a flag."""
    token = tmp_path / "token"
    token.write_text("t")
    made: list[Any] = []

    class Server:
        """Takes the shim and serves nothing."""

        def __init__(self, _port: int, shim: Any) -> None:
            made.append(shim)

        def serve_forever(self) -> None:
            """Return at once."""

    monkeypatch.setenv("LOCAL_CODER_SHIM_KEY", "k" * 32)
    monkeypatch.setattr(ws, "_Server", Server)
    monkeypatch.setattr(ws, "RemoteWorker", lambda *_a: None)
    ws.main(["--port", "1", "--token-file", str(token), *flags])
    assert made[0].quick is bool(flags)
