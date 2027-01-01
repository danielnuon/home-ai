"""Real lead words: the lead prompt through the router to the local model (R-28, R-42; spec 10.3).

`EngineModel` turns the engine's `Prompt` into chat messages for the model's own chat template
(role prompt and thread summary as the system message, the branch's turns, then this turn's tool
calls and results), offers the lead's tools in the template's ``tools`` form, and sends the call
through the router, so it is routed by family, served from the pool and written to the ledger
(counts only). The visible words stream to the reply turn as the model writes them, with any
tool-call markup held back, and the Owner's Stop ends the stream at the next token.

Tool calls are read from what the chosen model writes: the Qwen chat templates' ``<tool_call>``
block, holding either JSON (``{"name", "arguments"}``) or the XML form
(``<function=name><parameter=key>value</parameter></function>``), or a reply that is a single JSON
object of that shape, the form the Phase 0a capability probe measured (CDR-0002).
"""

import json
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from aiplatform.inference.engine import Token
from aiplatform.inference.owner_hint import owner_hint
from aiplatform.inference.router import Payload, Request, Router, Signals
from aiplatform.inference.worker import Priority
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.tools import TOOL_SCHEMAS

TOOL_OPEN = "<tool_call>"
FUNCTION_OPEN = "<function="
_MARKERS = (TOOL_OPEN, FUNCTION_OPEN)
_TOOL_BLOCK = re.compile(r"<tool_call>(.*?)(?:</tool_call>|$)", re.S)
_FUNCTION = re.compile(r"<function=([^>\s]+)>(.*?)(?:</function>|$)", re.S)
_PARAMETER = re.compile(r"<parameter=([^>\s]+)>\s?(.*?)\s?</parameter>", re.S)
_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.S)

EMIT_EVERY_S = 0.04
"""Streamed words reach the transcript at most this often, and once more at the end."""


def tool_definitions(names: list[str]) -> list[dict[str, Any]]:
    """The offered tools in the chat template's ``tools`` form, in the order given."""
    return [
        {"type": "function", "function": {"name": name} | TOOL_SCHEMAS[name]}
        for name in names
        if name in TOOL_SCHEMAS
    ]


def messages_for(prompt: Prompt) -> list[dict[str, Any]]:
    """The prompt as chat messages, most stable first (8.8.3), for the model's template."""
    system = prompt.role_prompt
    if prompt.summary:
        system += f"\n\nWhere this conversation stands: {prompt.summary}"
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
    last = max((i for i, (a, _) in enumerate(prompt.recent_turns) if a != "owner"), default=-1)
    # Find the index of the last owner turn
    last_owner = max(
        (i for i, (a, _) in enumerate(prompt.recent_turns) if a == "owner"), default=-1
    )
    for i, (author, text) in enumerate(prompt.recent_turns):
        role = "user" if author == "owner" else "assistant"
        if i == last:
            for tool, args, result in prompt.last_shown:
                messages += _tool_messages(tool, args, result)
        if text or role == "user":
            content = text
            if i == last_owner and prompt.note:
                content = f"{text}\n\n{prompt.note}"
            messages.append({"role": role, "content": content})
    for i, (tool, result) in enumerate(prompt.tool_results):
        args = prompt.tool_args[i] if i < len(prompt.tool_args) else {}
        messages += _tool_messages(tool, args, result)
    return messages


def _tool_messages(tool: str, args: dict[str, Any], result: str) -> list[dict[str, Any]]:
    """One tool call and what it returned, as the chat template wants them."""
    call = {"type": "function", "function": {"name": tool, "arguments": args}}
    return [
        {"role": "assistant", "content": "", "tool_calls": [call]},
        {"role": "tool", "name": tool, "content": result},
    ]


def parse_reply(text: str) -> ModelReply:
    """The model's words, or the first tool call in them.

    Args:
        text: Everything the model wrote outside its thinking block.

    Returns:
        A reply with ``tool`` set when the model called one, else its words.
    """
    block = _TOOL_BLOCK.search(text)
    function = _FUNCTION.search(text)
    if block is not None:
        body = block.group(1)
        if body.lstrip().startswith(FUNCTION_OPEN):
            # XML form: its value may itself hold a ``</tool_call>`` (a test string, a heredoc),
            # so read on to ``</function>`` instead of stopping at the first closing tag.
            body = text[block.start(1) :]
        found = _tool_from(body)
    elif function is not None:
        found = _tool_from(function.group(0))
    else:
        found = _whole_json(text)
    if found is not None:
        return ModelReply(tool=found[0], args=found[1])
    return ModelReply(text=visible(text).strip())


def _tool_from(body: str) -> tuple[str, dict[str, Any]] | None:
    """A tool call from the inside of a ``<tool_call>`` block, in JSON or XML form."""
    function = _FUNCTION.search(body)
    if function is not None:
        args = {k: _value(v) for k, v in _PARAMETER.findall(function.group(2))}
        return function.group(1).strip(), args
    return _whole_json(body)


def _whole_json(text: str) -> tuple[str, dict[str, Any]] | None:
    """A reply that is exactly one ``{"name", "arguments"}`` object, fenced or not."""
    stripped = text.strip()
    fenced = _FENCE.match(stripped)
    if fenced is not None:
        stripped = fenced.group(1)
    if not stripped.startswith("{"):
        return None
    try:
        value = json.loads(stripped)
    except ValueError:
        return None
    if not isinstance(value, dict) or not isinstance(value.get("name"), str):
        return None
    args = value.get("arguments", value.get("parameters", {}))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    return value["name"], args if isinstance(args, dict) else {}


def _value(raw: str) -> Any:
    """An XML-form parameter: JSON when it parses, else the text."""
    try:
        return json.loads(raw)
    except ValueError:
        return raw.strip()


def visible(text: str) -> str:
    """The part of ``text`` to show while it streams: up to any tool-call markup.

    A tail that could be the start of a marker is held back until it can't be.
    """
    cut = min((i for i in (text.find(m) for m in _MARKERS) if i >= 0), default=len(text))
    shown = text[:cut]
    for marker in _MARKERS:
        for n in range(len(marker) - 1, 0, -1):
            if shown.endswith(marker[:n]):
                return shown[: len(shown) - n]
    return shown


@dataclass
class _Collector:
    """Gathers one call's answer tokens, restarting when the worker retries a loop."""

    stream: Stream | None
    attempt: int = 0
    parts: list[str] = field(default_factory=list)
    shown: str = ""
    emitted_at: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def __call__(self, token: Token, attempt: int) -> None:
        with self.lock:
            if attempt != self.attempt:
                self.attempt, self.parts = attempt, []
            if token.reasoning:
                return
            self.parts.append(token.text)
            self.show(final=False)

    def text(self) -> str:
        return "".join(self.parts)

    def show(self, *, final: bool) -> None:
        """Send the visible words on, throttled while streaming."""
        if self.stream is None:
            return
        now = time.monotonic()
        shown = visible(self.text()).strip()
        if shown == self.shown or (not final and now - self.emitted_at < EMIT_EVERY_S):
            return
        self.shown, self.emitted_at = shown, now
        self.stream.on_text(shown)


@dataclass
class EngineModel:
    """The lead's model on the real engine: one routed call per step of the lead loop."""

    router: Router
    calls: int = 0

    def reply(self, prompt: Prompt, stream: Stream | None = None) -> ModelReply:
        """Route the prompt to the lead's family model and read its answer or tool call."""
        collector = _Collector(stream)
        payload = Payload(
            messages=tuple(messages_for(prompt)),
            tools=tuple(tool_definitions(prompt.tools)),
            on_token=collector,
        )
        if stream is not None:
            payload.cancel = stream.cancel
        records = self.router.route(
            Request(
                role=prompt.lead,
                prompt_tokens=prompt.tokens(),
                priority=Priority.INTERACTIVE,
                task_id=prompt.session_id,
                signals=Signals(owner_hint=owner_hint(prompt.last_owner_text())),
            ),
            payload,
        )
        self.calls += 1
        stopped = bool(records) and records[-1].stop_reason == "cancelled"
        reply = parse_reply(collector.text())
        if reply.tool is not None and not stopped:
            return reply
        collector.show(final=True)
        text = visible(collector.text()).strip() if stopped else reply.text
        return ModelReply(text=text, streamed=stream is not None, stopped=stopped)
