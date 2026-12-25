"""Keep a long run's prompt under the model's context target.

The worker refuses a CODE prompt over 32,768 tokens. The run then ended at once, its work was
thrown away and the task was blocked: 20 times from 2026-12-21 to 25, usually near step 70 with
only lint left to fix. Shortening the oldest steps is what let the same small models finish long
runs elsewhere, so ``run.py`` does it, and only when the prompt would no longer fit.

The saved trajectory keeps every message whole.
"""

import json
from typing import Any

HIGH_CHARS = 122_000
"""Shorten when the prompt is longer. The worker counts four characters a token, so its limit is
131,072 characters; the rest covers the tool's description and how the messages are packed."""

LOW_CHARS = 70_000
"""Shorten down to this, so that it happens once in many steps: each time, the model has to read
the whole prompt again."""

HEAD = 2
"""The system prompt and the task are never shortened."""

RECENT = 10
"""The newest messages that stay whole: five steps."""

SHORT = 400
"""Text up to this long stays: removing it would save nothing."""

GONE_OUTPUT = "[older output removed to save space; run the command again if you need it]"
GONE_COMMAND = "\n# [the rest of this older command was removed to save space; it ran in full]"


def size(messages: list[dict[str, Any]]) -> int:
    """The prompt's length in characters, as the worker shim counts it.

    The shim drops earlier thinking before it counts, so that is left out here too.
    """
    sent = ("role", "content", "tool_calls")
    return sum(len(json.dumps({k: m[k] for k in sent if m.get(k)})) for m in messages)


def _shorter_call(call: dict[str, Any]) -> dict[str, Any]:
    """A tool call whose long command keeps only its start; anything odd comes back unchanged."""
    function = call.get("function") or {}
    try:
        command = json.loads(function.get("arguments") or "")["command"]
    except (ValueError, KeyError, TypeError):
        return call
    if not isinstance(command, str) or len(command) <= SHORT:
        return call
    kept = json.dumps({"command": command[: SHORT // 2] + GONE_COMMAND})
    return call | {"function": function | {"arguments": kept}}


def _shorter(message: dict[str, Any]) -> dict[str, Any]:
    """An older message without its long output, or with only the start of its words and command."""
    content = message.get("content")
    if message.get("role") == "tool":
        if isinstance(content, str) and len(content) > SHORT:
            return message | {"content": GONE_OUTPUT}
    elif message.get("role") == "assistant":
        if isinstance(content, str) and len(content) > SHORT // 2:
            message = message | {"content": content[: SHORT // 2] + " [...]"}
        if message.get("tool_calls"):
            calls = [_shorter_call(call) for call in message["tool_calls"]]
            message = message | {"tool_calls": calls}
    return message


class Trimmer:
    """Shortens one run's older messages, and keeps them the same from call to call.

    A prompt that changes near its start can't use the model's cache, so the border between short
    and whole messages moves only when the prompt is too long again.
    """

    def __init__(self) -> None:
        """Start with every message whole."""
        self._border = HEAD
        self._first = HEAD

    def fit(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The messages to send, shortened when they would not fit.

        Args:
            messages: The whole conversation; it is not changed.

        Returns:
            The head, then the steps in their order. In a very long run the oldest steps are
            missing, because even shortened they would fill the prompt.
        """
        sent = self._cut(messages)
        for recent in (RECENT, 2):
            if size(sent) <= HIGH_CHARS:
                return sent
            newest = len(messages) - recent
            while size(sent) > LOW_CHARS and self._border < newest:
                self._border += 1
                sent = self._cut(messages)
            while size(sent) > LOW_CHARS and self._first < newest:
                self._first += 1
                # A command's result may not come first: it belongs to the step before it.
                while self._first < newest and messages[self._first].get("role") == "tool":
                    self._first += 1
                sent = self._cut(messages)
        return sent

    def _cut(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The head, the shortened steps up to the border, and the whole ones after it."""
        older = [_shorter(message) for message in messages[self._first : self._border]]
        return [*messages[:HEAD], *older, *messages[max(self._first, self._border) :]]
