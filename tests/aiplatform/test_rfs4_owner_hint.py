"""Tests for the Owner hint detection and its integration in EngineModel.

Verifies:
- owner_hint() correctly identifies positive and negative signals.
- EngineModel.reply passes the hint through Signals.
- The hint comes only from last_owner_text(), not from tool results,
  summary, or a lead's turn.
- Two calls for one owner message both have the hint; the next plain
  message does not. No request has a step id.
"""

from dataclasses import dataclass, field
from typing import Any

from aiplatform.inference.owner_hint import owner_hint
from aiplatform.inference.router import Request
from aiplatform.pipeline_engine.engine_model import EngineModel
from aiplatform.pipeline_engine.model import Prompt

# ---------------------------------------------------------------------------
# owner_hint table tests
# ---------------------------------------------------------------------------


@dataclass
class _HintCase:
    """One row in the owner_hint table."""

    text: str
    expected: bool
    label: str


HINT_TABLE: list[_HintCase] = [
    # Positive cases
    _HintCase("think hard", True, "think hard"),
    _HintCase("THINK HARD", True, "think hard upper case"),
    _HintCase("think\nhard", True, "think hard with line break"),
    _HintCase("think   harder", True, "think harder with extra spaces"),
    _HintCase("THINK HARDER", True, "think harder upper case"),
    _HintCase("use the best model", True, "use the best model"),
    _HintCase("USE THE BEST MODEL", True, "use the best model upper case"),
    _HintCase("/deep", True, "/deep at start"),
    _HintCase("/deep ", True, "/deep followed by space"),
    _HintCase("/deep\n", True, "/deep followed by newline"),
    _HintCase("/deep think hard", True, "/deep with extra text"),
    # Negative cases
    _HintCase("/deeper", False, "/deeper (not /deep)"),
    _HintCase("say /deep please", False, "/deep in the middle"),
    _HintCase("rethink hardware", False, "rethink hardware"),
    # Negations
    _HintCase("don't think hard", False, "don't negation"),
    _HintCase("do not think hard", False, "do not negation"),
    _HintCase("no need to think hard", False, "no need to negation"),
    _HintCase("never think hard", False, "never negation"),
    _HintCase("don't use the best model", False, "don't negation best model"),
    _HintCase("do not use the best model", False, "do not negation best model"),
    _HintCase("no need to use the best model", False, "no need to negation best model"),
    _HintCase("never use the best model", False, "never negation best model"),
    # Fenced code block
    _HintCase("```\nthink hard\n```", False, "think hard in fenced block"),
    # Quoted line
    _HintCase("> think hard", False, "think hard in quoted line"),
    # Empty
    _HintCase("", False, "empty string"),
]


def test_owner_hint_table() -> None:
    """Every row in the owner_hint table produces the expected result."""
    for case in HINT_TABLE:
        result = owner_hint(case.text)
        assert result == case.expected, (
            f"{case.label}: expected {case.expected}, got {result} for text={case.text!r}"
        )


# ---------------------------------------------------------------------------
# Fake router for integration tests
# ---------------------------------------------------------------------------


@dataclass
class _FakeRouter:
    """Records every Request passed to route()."""

    requests: list[Request] = field(default_factory=list)

    def route(self, request: Request, payload: Any = None) -> list:
        self.requests.append(request)
        return []


# ---------------------------------------------------------------------------
# Integration: EngineModel passes the hint
# ---------------------------------------------------------------------------


def _make_prompt(owner_text: str) -> Prompt:
    """Build a minimal Prompt with the given owner text as the last turn."""
    return Prompt(
        lead="owner",
        session_id="sess-1",
        role_prompt="system",
        tools=[],
        recent_turns=[("owner", owner_text)],
    )


def test_plain_message_has_no_hint() -> None:
    """A plain owner message without hint phrases yields False."""
    router = _FakeRouter()
    engine = EngineModel(router=router)
    prompt = _make_prompt("hello world")
    engine.reply(prompt)
    assert len(router.requests) == 1
    assert router.requests[0].signals.owner_hint is False


def test_think_hard_message_has_hint() -> None:
    """An owner message with 'think hard' yields True."""
    router = _FakeRouter()
    engine = EngineModel(router=router)
    prompt = _make_prompt("think hard about this")
    engine.reply(prompt)
    assert len(router.requests) == 1
    assert router.requests[0].signals.owner_hint is True


def test_phrase_in_tool_result_gives_false() -> None:
    """The phrase in a tool result does not count as a hint."""
    router = _FakeRouter()
    engine = EngineModel(router=router)
    prompt = Prompt(
        lead="owner",
        session_id="sess-1",
        role_prompt="system",
        tools=[],
        recent_turns=[("owner", "hello")],
        tool_results=[("tool", "think hard")],
    )
    engine.reply(prompt)
    assert len(router.requests) == 1
    assert router.requests[0].signals.owner_hint is False


def test_phrase_in_summary_gives_false() -> None:
    """The phrase in the summary does not count as a hint."""
    router = _FakeRouter()
    engine = EngineModel(router=router)
    prompt = Prompt(
        lead="owner",
        session_id="sess-1",
        role_prompt="system",
        tools=[],
        recent_turns=[("owner", "hello")],
        summary="think hard",
    )
    engine.reply(prompt)
    assert len(router.requests) == 1
    assert router.requests[0].signals.owner_hint is False


def test_lead_turn_gives_false() -> None:
    """A lead's turn (not owner) does not count as a hint."""
    router = _FakeRouter()
    engine = EngineModel(router=router)
    prompt = Prompt(
        lead="owner",
        session_id="sess-1",
        role_prompt="system",
        tools=[],
        recent_turns=[("assistant", "think hard")],
    )
    engine.reply(prompt)
    assert len(router.requests) == 1
    assert router.requests[0].signals.owner_hint is False


def test_two_calls_same_owner_message_both_have_hint() -> None:
    """Two calls for one owner message both have the hint."""
    router = _FakeRouter()
    engine = EngineModel(router=router)
    prompt = _make_prompt("think hard about this")
    engine.reply(prompt)
    engine.reply(prompt)
    assert len(router.requests) == 2
    assert router.requests[0].signals.owner_hint is True
    assert router.requests[1].signals.owner_hint is True


def test_next_plain_message_does_not_have_hint() -> None:
    """The next plain message after a hinted one does not have the hint."""
    router = _FakeRouter()
    engine = EngineModel(router=router)
    prompt1 = _make_prompt("think hard about this")
    engine.reply(prompt1)
    prompt2 = _make_prompt("just a plain message")
    engine.reply(prompt2)
    assert len(router.requests) == 2
    assert router.requests[0].signals.owner_hint is True
    assert router.requests[1].signals.owner_hint is False


def test_no_request_has_step_id() -> None:
    """No request has a step_id set."""
    router = _FakeRouter()
    engine = EngineModel(router=router)
    prompt = _make_prompt("think hard about this")
    engine.reply(prompt)
    for req in router.requests:
        assert req.signals.step_id == "", (
            f"Request should not have step_id, got {req.signals.step_id!r}"
        )
