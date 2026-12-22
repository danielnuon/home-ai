"""The model router: routing by family, the 9.3 cloud rules and the difficulty router.

Routing by family (8.5): the caller's role gives its family, a pin on the role or family wins,
and the family's assigned model serves the call through the worker. Every call, whatever its
outcome, is written to ``ledger.db`` ``calls`` (8.8.1).

Difficulty routing (8.10) runs with its deterministic rules only, on local tiers only, until a
cloud provider is enabled (decision 207): an Owner hint nominates T2, R2 work T1, and a step that
failed its gate once T1 and twice T2. A step keeps its highest tier across attempts. A tier a role
sets for itself is ignored and counted. T2 uses the family's strong model only when it is loaded;
chat then falls back to T1 at once, and batch work waits for that model's window.

The 9.3 rules are all here, and with cloud off the first one refuses every call, so every call
runs locally and the platform stays at $0. Rule 5 is never taken on trust: a caller's
``pii_clear`` can only narrow it. The router itself scans every string in the payload it would
send, message text, tool names, descriptions and parameter names alike, and a call with no
payload or only blank messages has nothing proven clear, so it stays local (spec v2 §4.3).
"""

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from aiplatform.inference.arbiter import Mode, ModeState
from aiplatform.inference.families import SPECS, Family
from aiplatform.inference.ledger import CallRecord, Ledger
from aiplatform.inference.lock import ModelsLock
from aiplatform.inference.scrubber import scan
from aiplatform.inference.worker import Call, NotLoaded, Priority, TokenSink

ROUTER_VERSION = "rules-1"
TIERS = ("T0", "T1", "T2", "T3")


@dataclass(frozen=True)
class CloudContext:
    """The facts the 9.3 rules read for one call (all from trusted metadata).

    Attributes:
        enabled_at_point: A provider is enabled and the call is at a ``cloud.stages`` point.
        restricted: The workspace is restricted, or a path rule forces it (rule 2).
        policy_allows: The workspace policy is ``allowed``, or ``ask`` and approved (rule 3).
        budget_left: The spend ledger has budget at every scope (rule 4).
        pii_clear: The PII and secrets detector found nothing (rule 5).
    """

    enabled_at_point: bool = False
    restricted: bool = False
    policy_allows: bool = False
    budget_left: bool = False
    pii_clear: bool = False


def cloud_refusal(ctx: CloudContext) -> int | None:
    """The first 9.3 rule that refuses the call, or None when all five hold."""
    checks = (
        ctx.enabled_at_point,
        not ctx.restricted,
        ctx.policy_allows,
        ctx.budget_left,
        ctx.pii_clear,
    )
    for rule, ok in enumerate(checks, start=1):
        if not ok:
            return rule
    return None


def _strings(value: object) -> list[str]:
    """Every string in a JSON-like value, dictionary keys and numbers included, depth first."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [str(value)]  # a card or account number can arrive as a JSON number
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (*_strings(k), *_strings(v))]
    if isinstance(value, (list, tuple)):
        return [s for item in value for s in _strings(item)]
    return []


def payload_clear(payload: "Payload | None") -> bool:
    """Whether the scrubber finds nothing in what the call would send (9.3 rule 5).

    Args:
        payload: The messages and tools for the model, or None when the caller sent none.

    Returns:
        True only when some message content holds non-blank text and the scrubber finds nothing in
        any string of the messages or the tools. No payload, or only blank messages, is False:
        an unscanned call is never treated as clean.
    """
    if payload is None:
        return False
    content = [m.get("content") if isinstance(m, dict) else m for m in payload.messages]
    if not "".join(_strings(content)).strip():
        return False
    return scan("\n".join(_strings(payload.messages) + _strings(payload.tools))).clear


@dataclass(frozen=True)
class Signals:
    """Trusted signals the deterministic rules read (8.10).

    Attributes:
        owner_hint: "think hard", "use the best model" or ``/deep`` in Owner-written text.
        risk_class: The work item's risk class (15.4), if any.
        failed_gates: Gate failures of this step so far.
        step_id: The plan step or chat turn; a step's tier never drops.
        role_tier: A tier the caller asked for; ignored and counted.
    """

    owner_hint: bool = False
    risk_class: str = ""
    failed_gates: int = 0
    step_id: str = ""
    role_tier: str = ""


@dataclass
class Request:
    """A call as a role makes it: sizes and metadata, never content."""

    role: str
    prompt_tokens: int
    cached_tokens: int = 0
    priority: Priority = Priority.INTERACTIVE
    task_id: str | None = None
    signals: Signals = field(default_factory=Signals)
    cloud: CloudContext = field(default_factory=CloudContext)


@dataclass
class Payload:
    """What the model reads and where its words go; never written to the ledger.

    Attributes:
        messages: The chat for the model's template.
        tools: Tool definitions for the template.
        on_token: Receives each token as it streams.
        cancel: Set to stop the stream (the Owner's Stop).
    """

    messages: tuple[dict[str, Any], ...] = ()
    tools: tuple[dict[str, Any], ...] = ()
    on_token: TokenSink | None = None
    cancel: threading.Event = field(default_factory=threading.Event)


class PoolView(Protocol):
    """What the router reads of the pool: the arbiter, or the worker service's report of it."""

    @property
    def lock(self) -> ModelsLock:
        """The ``models.lock`` in force."""
        ...

    @property
    def state(self) -> ModeState:
        """The mode and loaded models."""
        ...

    @property
    def mode(self) -> Mode:
        """The current pool mode."""
        ...

    def switches_last_hour(self) -> int:
        """Switches into S, I or B in the rolling hour."""
        ...


class Runs(Protocol):
    """Anything that serves worker calls: the in-process worker, or the worker service's client."""

    @property
    def arbiter(self) -> PoolView:
        """The pool the calls run on."""
        ...

    def run(self, call: Call) -> list[CallRecord]:
        """Serve a call; one record per attempt."""
        ...


@dataclass(frozen=True)
class Nomination:
    """The difficulty router's answer."""

    tier: str
    signals: tuple[str, ...]


class Deferred(RuntimeError):
    """Batch work that waits for its model's window (specialist family, or T2 not loaded)."""


class Router:
    """Routes each call to a model, runs it, and records it."""

    def __init__(self, worker: Runs, ledger: Ledger, roles: dict[str, Family]) -> None:
        """Bind the router to the worker, the ledger and the role-to-family table (14.3)."""
        self.worker = worker
        self.ledger = ledger
        self.roles = roles
        self.step_tiers: dict[str, str] = {}
        self.ignored_role_tiers = 0
        self.nominate_ms: list[float] = []

    def family_of(self, role: str) -> Family:
        """The role's family; an unknown role is refused."""
        try:
            return self.roles[role]
        except KeyError:
            raise PermissionError(f"role {role!r} has no task family") from None

    def nominate(self, signals: Signals) -> Nomination:
        """The deterministic rules of 8.10, up-only within a step, local tiers only."""
        start = time.perf_counter()
        if signals.role_tier:
            self.ignored_role_tiers += 1
        tier, reasons = "T0", []
        if signals.owner_hint:
            tier, reasons = "T2", ["owner_hint"]
        elif signals.failed_gates >= 2:
            tier, reasons = "T2", ["failed_gate"]
        elif signals.failed_gates == 1:
            tier, reasons = "T1", ["failed_gate"]
        elif signals.risk_class == "R2":
            tier, reasons = "T1", ["risk_class"]
        if signals.step_id:
            tier = max(tier, self.step_tiers.get(signals.step_id, "T0"))
            self.step_tiers[signals.step_id] = tier
        self.nominate_ms.append((time.perf_counter() - start) * 1000)
        return Nomination(tier, tuple(reasons))

    def route(self, request: Request, payload: Payload | None = None) -> list[CallRecord]:
        """Route, run and record one call; every attempt is in the ledger, never its words."""
        family = self.family_of(request.role)
        nomination = self.nominate(request.signals)
        refused = cloud_refusal(request.cloud)
        if refused is None and not payload_clear(payload):
            refused = 5
        served, call = self._serve(family, nomination.tier, request)
        if payload is not None:
            call.messages, call.tools = payload.messages, payload.tools
            call.on_token, call.cancel = payload.on_token, payload.cancel
        try:
            records = self.worker.run(call)
        except NotLoaded as exc:
            raise Deferred(str(exc)) from exc
        for record in records:
            record.tier_nominated = nomination.tier
            record.tier_served = served
            record.top_signals = list(nomination.signals)
            record.router_version = ROUTER_VERSION
            record.cloud_refused_rule = refused
            self.ledger.record(record)
        return records

    def _serve(self, family: Family, tier: str, request: Request) -> tuple[str, Call]:
        """The tier actually served and the worker call for it."""
        lock = self.worker.arbiter.lock
        call = Call(
            family=family,
            role=request.role,
            prompt_tokens=request.prompt_tokens,
            cached_tokens=request.cached_tokens,
            priority=request.priority,
            task_id=request.task_id,
            think=lock.assignments[family].reasoning != "off",
        )
        if tier in ("T2", "T3"):
            strong = lock.assignments[family].strong_model
            if strong and strong in self.worker.arbiter.state.loaded:
                call.think, call.model = True, strong
                return "T2", call
            if request.priority is not Priority.INTERACTIVE and strong:
                raise Deferred(f"T2 for {family} waits for {strong}'s batch window")
            tier = "T1"
        if tier == "T1":
            call.think = True
            call.reasoning_budget = max(SPECS[family].reasoning_ceiling * 2, 1024)
        return tier, call
