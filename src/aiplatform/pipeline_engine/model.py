"""The lead's model: the prompt the engine assembles, and the reply it gets back (spec 15.8.8).

The engine builds every lead prompt itself, most stable section first (8.8.3): role prompt,
tools, the thread's summary, the recent turns of the branch on show, then this turn's tool
results. ``RoutedModel`` sends each call through the Phase 2 router, so the call is routed by
family, served from the pool and written to the ledger like any other. Until the worker has a
real engine (R-28), the words come from ``StandInModel``: a deterministic script that reads the
Owner's last message and answers or calls a tool, enough to exercise every path of the loop.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from aiplatform.inference.router import Request, Router
from aiplatform.inference.tokens import Section, check_prompt_order
from aiplatform.inference.worker import Priority

TEMPLATE = [
    Section("role_prompt"),
    Section("tools"),
    Section("summary"),
    Section("recent_turns"),
    Section("tool_results", volatile=True),
]
"""The lead prompt's sections. ``check_prompt_order`` accepts it; a test holds it to that."""


@dataclass
class Prompt:
    """One lead prompt, by section. Turns are (author, text) pairs."""

    lead: str
    session_id: str
    role_prompt: str
    tools: list[str]
    summary: str = ""
    recent_turns: list[tuple[str, str]] = field(default_factory=list)
    tool_results: list[tuple[str, str]] = field(default_factory=list)

    def tokens(self) -> int:
        """An estimate of the prompt's length in tokens (four characters a token)."""
        text = self.role_prompt + " ".join(self.tools) + self.summary
        text += "".join(t for _, t in self.recent_turns) + "".join(t for _, t in self.tool_results)
        return len(text) // 4 + 1

    def last_owner_text(self) -> str:
        """What the Owner wrote last on this branch."""
        return next((t for a, t in reversed(self.recent_turns) if a == "owner"), "")


@dataclass(frozen=True)
class ModelReply:
    """The model's answer: words for the Owner, or one tool call."""

    text: str = ""
    tool: str | None = None
    args: dict[str, Any] = field(default_factory=dict)


class LeadModel(Protocol):
    """Anything that answers a lead prompt."""

    def reply(self, prompt: Prompt) -> ModelReply:
        """One model call."""
        ...


_INTENTS: tuple[tuple[tuple[str, ...], str, dict[str, Any]], ...] = (
    (("run ", "shell", "command", "terminal"), "exec.run", {"class": "tool", "cmd": ["sh"]}),
    (("read the file", "open the file", "read file", "cat "), "fs.read", {"path": "notes.txt"}),
    (("browse", "website"), "browser.task", {"url": "https://example.com"}),
    (("status", "threads", "what's open", "whats open"), "work.status", {}),
    (("pool", "model", "health"), "platform.status", {}),
    (("who ", "directory", "employee"), "directory.search", {}),
    (("cost", "spend"), "cost.status", {}),
    (("resolve", "that's all", "thats all", "all done"), "work.propose_resolution", {}),
)


def plain(result: str) -> str:
    """A tool result in words: the stand-in reads the JSON back the way a model would."""
    try:
        value = json.loads(result)
    except ValueError:
        return result
    return _words(value)


def _words(value: Any) -> str:
    if isinstance(value, dict):
        if "title" in value and "state" in value:
            return f"{value['title']} ({value['state']})"
        return "; ".join(f"{k.replace('_', ' ')} {_words(v)}" for k, v in value.items())
    if isinstance(value, list):
        return ", ".join(_words(v) for v in value[:5]) or "none"
    return str(value)


@dataclass
class StandInModel:
    """A deterministic stand-in for the CONVERSE model; keeps every prompt it was given."""

    prompts: list[Prompt] = field(default_factory=list)

    def reply(self, prompt: Prompt) -> ModelReply:
        """Call a tool the Owner's words ask for, or answer, using any tool result."""
        self.prompts.append(prompt)
        if prompt.tool_results:
            tool, result = prompt.tool_results[-1]
            return ModelReply(text=f"{prompt.lead} here. I asked {tool}: {plain(result)}.")
        said = prompt.last_owner_text()
        lowered = said.lower()
        for words, tool, args in _INTENTS:
            if any(w in lowered for w in words):
                return ModelReply(tool=tool, args=dict(args) | {"query": said[:80]})
        lines = [f"{prompt.lead} here, on the stand-in model until the Mac runs the real one."]
        if prompt.summary:
            lines.append(f"Picking up from where we left off: {prompt.summary}")
        lines.append(f"You said: “{said[:160]}”")
        return ModelReply(text=" ".join(lines))


@dataclass
class RoutedModel:
    """Sends each call through the router (pool, tiers, ledger), then takes the words."""

    router: Router
    words: LeadModel
    calls: int = 0

    def reply(self, prompt: Prompt) -> ModelReply:
        """Route and record the call as the lead's role, then answer it."""
        self.router.route(
            Request(
                role=prompt.lead,
                prompt_tokens=prompt.tokens(),
                priority=Priority.INTERACTIVE,
                task_id=prompt.session_id,
            )
        )
        self.calls += 1
        return self.words.reply(prompt)


def template_problems() -> list[str]:
    """Problems with the lead prompt's section order; empty when the router would accept it."""
    return check_prompt_order(TEMPLATE)
