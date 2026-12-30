"""An OpenAI-compatible front for the platform's MLX worker, for the local coding agent.

The local coder (decision 226) speaks the OpenAI chat API through LiteLLM. While the platform's
MLX worker (decision 224) holds the resident model, a second copy does not fit the pool, so
`run.py` starts this shim instead of its own `mlx_lm.server`. It turns each
``POST /v1/chat/completions`` into one CODE call on the worker at ``BATCH`` priority (Owner chat
pauses it, 8.5), with thinking on, and turns the answer back into a chat completion with the
first tool call parsed the way the lead loop parses it (`engine_model.parse_reply`).

It runs under the platform's own Python (`/opt/aiplatform/venv/bin/python`), listens on loopback
only, and refuses a request without the bearer key `run.py` gives it, so it does not open the
worker to callers that lack the worker's token. Non-streaming only: LiteLLM's `completion` as
mini-swe-agent calls it does not stream.

`run.py` starts it as ``python -I worker_shim.py --port 8421 --token-file <worker.token>`` with
the shim's own key in the ``LOCAL_CODER_SHIM_KEY`` environment variable.
"""

import argparse
import dataclasses
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

# The checkout's own `aiplatform` first, so a parser fix in the branch reaches the shim before
# it is installed to /opt/aiplatform; the installed venv still provides the dependencies.
_SRC = Path(__file__).resolve().parents[2] / "src"
if (_SRC / "aiplatform").is_dir():
    sys.path.insert(0, str(_SRC))

from aiplatform.inference.client import RemoteWorker  # noqa: E402
from aiplatform.inference.engine import Token  # noqa: E402
from aiplatform.inference.families import Family  # noqa: E402
from aiplatform.inference.lock import ModelsLock  # noqa: E402
from aiplatform.inference.worker import Call, ContextTooLong, Priority  # noqa: E402
from aiplatform.pipeline_engine.engine_model import parse_reply, visible  # noqa: E402

ROLE = "local-coder"
"""The role name the worker's ledger records for these calls."""
RUN_ID = f"{ROLE}-{uuid.uuid4().hex[:8]}"
"""This run's task id: one shim serves one run, so its prompt cache is the run's own.
Runs side by side used to share one cache key and overwrite each other's cache."""

CHARS_PER_TOKEN = 4
"""The estimate for the worker's context check (Qwen's tokenizer gives about 4 characters a
token on code and English); the engine measures the real prefill."""

MAX_BODY = 4 * 1024 * 1024

REASONING_BUDGET = int(os.environ.get("LOCAL_CODER_REASONING", "6000"))
"""Thinking tokens per call. The CODE family's 4,096 ceiling ended calls with no answer on long
task contexts (the first A1 run). 12,000 was too slow the other way: a call that thinks to the cap
leaves no answer anyway and costs about 3 minutes before the no-thinking retry (R-65 replay,
2026-12-09). 6,000 halves that, and the retry still answers."""

QUICK_BUDGET = 3000
"""Thinking tokens per call in a quick run. In 833 runs (2026-12-25 to 30) about one call in 37
passed 6,000 tokens, mostly to run a command of one line; those calls took a quarter of all the
time, and every run that ran out of time had at least two of them."""

THOUGHT_TAIL = 2000
"""Characters of a capped thought that a quick run's answer gets to see."""

SEED_LIMIT = 2**31
"""Seeds are 1 to one less than this; the engine reads seed 0 as "always the likeliest token"."""

REVIEW_REASONING = 2000
"""Thinking tokens per step of a review, a third of the coder's, because the reviewer model
writes about a quarter as fast."""


def to_call(body: dict[str, Any], review_model: str = "") -> Call:
    """One worker call from a chat-completions request.

    Assistant tool calls carry their arguments as a JSON string in the OpenAI form; the model's
    chat template wants an object, so they are decoded here.

    Raises:
        ValueError: ``messages`` is missing or not a list of objects with a role.
    """
    raw = body.get("messages")
    if not isinstance(raw, list) or not all(isinstance(m, dict) and "role" in m for m in raw):
        raise ValueError("messages must be a list of {role, content} objects")
    messages = []
    for message in raw:
        message = dict(message)
        # Earlier thinking is for the timeline only (decision 257): sending it back would grow
        # every prompt and change what the prompt cache holds.
        message.pop("reasoning_content", None)
        if message.get("tool_calls"):
            message["tool_calls"] = [_decoded(c) for c in message["tool_calls"]]
        if message.get("content") is None:
            message["content"] = ""
        messages.append(message)
    tools = body.get("tools") or []
    size = len(json.dumps(messages)) + len(json.dumps(tools))
    call = Call(
        family=Family.CODE,
        role=ROLE,
        prompt_tokens=size // CHARS_PER_TOKEN,
        priority=Priority.BATCH,
        think=True,
        reasoning_budget=REASONING_BUDGET,
        task_id=RUN_ID,
        messages=tuple(messages),
        tools=tuple(tools),
    )
    if review_model:
        return dataclasses.replace(
            call, family=Family.REVIEW, model=review_model, reasoning_budget=REVIEW_REASONING
        )
    return call


def decide_now(messages: tuple[dict[str, Any], ...], thought: str) -> tuple[dict[str, Any], ...]:
    """The conversation with the end of a capped thought, and a request to act on it.

    It goes at the end of the last message, so the model's cache of everything before it holds.

    Args:
        messages: The conversation that was sent.
        thought: The thinking that reached the cap.

    Returns:
        The messages to ask again with; the same ones when there is no thought or nothing to add to.
    """
    tail = thought.strip()[-THOUGHT_TAIL:]
    if not tail or not messages or not isinstance(messages[-1].get("content"), str):
        return messages
    note = (
        f"\n\n<your_notes>\n{tail}\n</your_notes>\n"
        "You have thought about this step long enough. Take the most likely next step now."
    )
    return (*messages[:-1], messages[-1] | {"content": messages[-1]["content"] + note})


def _decoded(call: dict[str, Any]) -> dict[str, Any]:
    """A tool call with its arguments as an object."""
    function = dict(call.get("function") or {})
    args = function.get("arguments")
    if isinstance(args, str):
        try:
            function["arguments"] = json.loads(args) if args.strip() else {}
        except ValueError:
            function["arguments"] = {}
    return {"type": "function", "function": function}


def to_completion(text: str, records: list[Any], model: str, thinking: str = "") -> dict[str, Any]:
    """The chat completion for the model's answer ``text``; ``thinking`` rides along apart.

    The thinking is returned as ``reasoning_content`` so the runner's timeline can show why the
    agent took a step when its answer is only a tool call; it is never part of the content.
    """
    reply = parse_reply(text)
    message: dict[str, Any] = {"role": "assistant", "content": None}
    if thinking.strip():
        message["reasoning_content"] = thinking.strip()
    if reply.tool is not None:
        message["content"] = visible(text).strip() or None
        message["tool_calls"] = [
            {
                "id": f"call_{uuid.uuid4().hex[:24]}",
                "type": "function",
                "function": {"name": reply.tool, "arguments": json.dumps(reply.args)},
            }
        ]
        finish = "tool_calls"
    else:
        message["content"] = reply.text
        last = records[-1].stop_reason if records else "stop"
        finish = "length" if last == "cap" else "stop"
    # The prompt is counted once (each attempt resends the same one); every attempt's output
    # counts, so a capped first attempt's thinking is not lost from the run's totals.
    prompt = records[-1].prompt_tokens if records else 0
    cached = records[-1].cached_tokens if records else 0
    completion = sum(r.reasoning_tokens + r.answer_tokens for r in records)
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
            "prompt_tokens_details": {"cached_tokens": cached},
            "completion_tokens_details": {
                "reasoning_tokens": sum(r.reasoning_tokens for r in records)
            },
        },
    }


_THOUGHT_CALL = re.compile(
    r"<tool_call>\s*<function=[^>\s]+>(?:(?!<tool_call>).)*</function>\s*(?:</tool_call>)?\s*\Z",
    re.S,
)
"""A complete tool call that ends the thinking. The model often writes its call there and stops,
which leaves an empty answer (389 of 25,469 calls in three days, 2026-12-24)."""
_FINISH = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
_FINISH_LINE = re.compile(rf"^{_FINISH}\b", re.M)
_STRAY_END = re.compile(r"(?:\s*(?:```|</parameter>|</function>|</tool_call>))+\s*\Z")


_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")


def _finish_command(text: str) -> str:
    """The finish command at the start of ``text``, without any words the model wrote after it.

    Left in, those words would run as shell commands, and an error there blocks the hand-in.
    """
    first, _, rest = text.partition("\n")
    opened = _HEREDOC.search(first)
    if opened is None:
        return _STRAY_END.sub("", first)
    lines = rest.split("\n")
    end = next((i for i, line in enumerate(lines) if line.strip() == opened.group(2)), None)
    if end is None:  # never closed: the shell reads to the end, which is the summary
        return _STRAY_END.sub("", text)
    return "\n".join([first, *lines[:end], opened.group(2)])


def recovered(text: str, thinking: str) -> str:
    """The reply with a tool call the model wrote in the wrong place put where it belongs.

    Two slips are repaired: a complete call at the very end of the thinking with an empty answer,
    and the finish command written as plain text. Anything else comes back unchanged, so the
    agent is still told that it called no tool.

    Args:
        text: What the model wrote outside its thinking.
        thinking: What it wrote inside.

    Returns:
        ``text``, or the call in the form ``parse_reply`` reads.
    """
    if not text.strip():
        call = _THOUGHT_CALL.search(thinking)
        return call.group(0).strip() if call else text
    finish = None if parse_reply(text).tool else _FINISH_LINE.search(text)
    if finish is None:
        return text
    command = _finish_command(text[finish.start() :])
    return json.dumps({"name": "bash", "arguments": {"command": command}})


_EMPTY_CAPS = 2
_DIRECT_REQUESTS = 3


class Shim:
    """The worker client and the key callers must present."""

    def __init__(
        self, worker: RemoteWorker, key: str, review_model: str = "", *, quick: bool = False
    ) -> None:
        """Serve calls on ``worker`` for callers holding ``key``; ``quick`` thinks shorter."""
        self.quick = quick and not review_model
        self.worker = worker
        self.key = key
        self.review_model = review_model
        self._state_lock = threading.Lock()
        self._empty_caps = 0
        self._direct_left = 0

    def _next_call(self, body: dict[str, Any]) -> Call:
        """Only this run can consume its short direct-response window."""
        call = to_call(body, self.review_model)
        if not self.review_model:
            # Without a seed the engine always takes the likeliest token. The coder then went round
            # in circles, and a retry replayed the failed attempt (the first tries' commands came
            # back word for word). Qwen recommends sampling for coding. Reviews keep seed 0, so
            # the comparison with the frontier reviews stays like for like.
            call = dataclasses.replace(call, seed=1 + secrets.randbelow(SEED_LIMIT - 1))
        if self.quick:
            # No calls without thinking after two capped ones: the cap costs half as much here,
            # and the answer already gets the end of the thought.
            return dataclasses.replace(call, reasoning_budget=QUICK_BUDGET)
        with self._state_lock:
            if self._direct_left:
                self._direct_left -= 1
                return dataclasses.replace(call, think=False, reasoning_budget=None)
        return call

    def _observe(self, retried: bool, answered: bool) -> None:
        """Prefer the fallback briefly after repeated empty replies where it actually worked."""
        with self._state_lock:
            if not answered:
                self._direct_left = 0
            self._empty_caps = self._empty_caps + 1 if retried and answered else 0
            if self._empty_caps >= _EMPTY_CAPS:
                self._direct_left = _DIRECT_REQUESTS
                self._empty_caps = 0

    def authorized(self, header: str | None) -> bool:
        """Whether ``header`` is ``Bearer <key>``, compared in constant time."""
        return hmac.compare_digest((header or "").encode(), f"Bearer {self.key}".encode())

    def complete(self, body: dict[str, Any]) -> dict[str, Any]:
        """Run one chat-completions request on the worker."""
        call = self._next_call(body)
        words: list[str] = []
        thoughts: list[str] = []
        attempts: list[int] = []

        def sink(token: Token, attempt: int) -> None:
            if attempts and attempt != attempts[-1]:
                words.clear()  # the loop guard's retry starts the answer again
                thoughts.clear()
            attempts.append(attempt)
            (thoughts if token.reasoning else words).append(token.text)

        call.on_token = sink
        records = self.worker.run(call)
        text = recovered("".join(words), "".join(thoughts))
        retry_needed = (
            call.think
            and not text.strip()
            and bool(records)
            and records[-1].stop_reason in {"cap", "finished"}
        )
        if retry_needed:
            # Thinking used the whole budget, or stopped, and left no answer (c7a: three such
            # replies in a row ended the run). Ask once more without thinking for an answer.
            words.clear()
            attempts.clear()  # the capped thinking stays: it is why the agent took this step
            retry = dataclasses.replace(call, think=False, reasoning_budget=None)
            if self.quick:
                retry = dataclasses.replace(
                    retry, messages=decide_now(call.messages, "".join(thoughts))
                )
            retry.on_token = sink
            records = [*records, *self.worker.run(retry)]
            text = recovered("".join(words), "")
        self._observe(retry_needed, bool(text.strip()))
        for r in records:
            # One line per worker call, for measuring the prompt cache and decode speed (R-65).
            sys.stderr.write(
                f"shim: call {RUN_ID} prompt {r.prompt_tokens} cached {r.cached_tokens}"
                f" prefill {r.prefill_tokens} in {r.prefill_ms:.0f} ms, think {r.reasoning_tokens}"
                f" answer {r.answer_tokens} in {r.decode_ms:.0f} ms, streams {r.streams},"
                f" stop {r.stop_reason}\n"
            )
        completion = to_completion(text, records, str(body.get("model", "")), "".join(thoughts))
        message = completion["choices"][0]["message"]
        calls = message.get("tool_calls") or []
        if not calls or "command" not in json.loads(calls[0]["function"]["arguments"]):
            # Kept for review: the agent's trajectory does not save replies it could not parse.
            stop = records[-1].stop_reason if records else "?"
            sys.stderr.write(f"shim: unparsed reply (stop {stop}, {len(text)} chars):\n{text}\n")
        return completion


class _Handler(BaseHTTPRequestHandler):
    server: "_Server"

    def log_message(self, format: str, *args: Any) -> None:  # the base class's name
        sys.stderr.write("shim: " + format % args + "\n")

    def _json(self, code: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        """``/v1/models``: the health check `run.py` and LiteLLM use."""
        if not self.server.shim.authorized(self.headers.get("Authorization")):
            self._json(401, {"error": {"message": "unauthorized"}})
        elif self.path == "/v1/models":
            self._json(200, {"object": "list", "data": [{"id": ROLE, "object": "model"}]})
        else:
            self._json(404, {"error": {"message": "not found"}})

    def do_POST(self) -> None:
        """``/v1/chat/completions``: one call on the worker."""
        if not self.server.shim.authorized(self.headers.get("Authorization")):
            self._json(401, {"error": {"message": "unauthorized"}})
            return
        if self.path != "/v1/chat/completions":
            self._json(404, {"error": {"message": "not found"}})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_BODY:
            self._json(413, {"error": {"message": "body missing or too large"}})
            return
        try:
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("the body must be a JSON object")
            if body.get("stream"):
                raise ValueError("streaming is not supported")
            self._json(200, self.server.shim.complete(body))
        except ContextTooLong as exc:
            error = {"message": str(exc), "code": "context_length_exceeded"}
            self._json(400, {"error": error})
        except ValueError as exc:
            self._json(400, {"error": {"message": str(exc)}})
        except Exception as exc:  # noqa: BLE001 - the worker failed; LiteLLM retries a 5xx
            self._json(502, {"error": {"message": f"{type(exc).__name__}: {exc}"[:300]}})


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, shim: Shim) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.shim = shim


def main(argv: list[str] | None = None) -> None:
    """Serve on 127.0.0.1 until stopped."""
    parser = argparse.ArgumentParser(prog="worker_shim.py")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--review-model", default="")
    parser.add_argument("--quick", action="store_true", help="half the thinking per call")
    args = parser.parse_args(argv)
    key = os.environ.get("LOCAL_CODER_SHIM_KEY", "")
    if len(key) < 32:
        sys.exit("LOCAL_CODER_SHIM_KEY must hold a random key of at least 32 characters")
    # The client reads the lock only for the pool report, which the shim never asks for.
    worker = RemoteWorker(cast(ModelsLock, None), args.token_file.read_text().strip())
    _Server(args.port, Shim(worker, key, args.review_model, quick=args.quick)).serve_forever()


if __name__ == "__main__":
    main()
