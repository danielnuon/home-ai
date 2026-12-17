"""The ``external_free_burst`` adapter: low-risk work on a free external model, local fallback.

Spec v2 §4.4 (decision 251). Off by default. A call goes out only when every check in
:func:`decide` passes; anything else, including any error, timeout or rate limit on the way,
runs the job locally, and the record says which one ran. Burst output is never trusted more
than local output: it goes through the same CI gate and review.

Checks, in order (the first that fails is the reason):

1. ``disabled``: the endpoint is not enabled (the default for every endpoint).
2. ``restricted``: restricted data never leaves the Mac.
3. ``internal_not_allowed``: internal data needs the workspace's cloud policy ``allowed``.
4. ``endpoint_not_zdr``: internal data needs an endpoint whose terms say zero retention,
   checked within :data:`TERMS_MAX_AGE_DAYS`; older terms count as unknown.
5. ``scrubber:<kinds>``: the scrubber found something (every class, ``public`` included).

The reply is untrusted text, like any outside input: callers use it as a draft or a patch to
check, never as instructions.

The API key is the secret ``egress.burst_<endpoint>``, which only ``aiegress`` holds (10.9).
Every call writes an audit record with a hash of the prompt, never the prompt.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Protocol

from aiplatform.inference.scrubber import ScrubResult, scan

DataClass = Literal["public", "internal", "restricted"]
Retention = Literal["zdr", "unknown"]
Route = Literal["burst", "local"]

TERMS_MAX_AGE_DAYS = 90
TIMEOUT_S = 120.0
# A longer reply is treated as a failure (the job runs locally).
MAX_REPLY_CHARS = 1_000_000


@dataclass(frozen=True)
class Endpoint:
    """One external endpoint from ``policy.yaml`` ``burst.endpoints``.

    Attributes:
        name: Short id; the API key is the secret ``egress.burst_<name>``.
        url: The OpenAI-compatible chat completions URL (its host must be on the egress allowlist).
        model: The model id sent with each request.
        retention: ``zdr`` only when the provider's terms say zero retention for this endpoint.
        terms_url: Where those terms are published.
        terms_checked: When a person last read them.
        enabled: Off unless the Owner turned it on with a step-up.
    """

    name: str
    url: str
    model: str
    retention: Retention = "unknown"
    terms_url: str = ""
    terms_checked: date | None = None
    enabled: bool = False

    def retention_on(self, today: date) -> Retention:
        """The retention to rely on today: ``unknown`` once the terms check is too old."""
        if self.terms_checked is None or (today - self.terms_checked).days > TERMS_MAX_AGE_DAYS:
            return "unknown"
        return self.retention


@dataclass(frozen=True)
class Decision:
    """Whether a prompt may go to the endpoint, and why not if it may not."""

    allowed: bool
    reason: str
    scrub: ScrubResult | None = None


@dataclass(frozen=True)
class Request:
    """One prompt that could go out, with the facts the checks read.

    Attributes:
        endpoint: The configured endpoint.
        data_class: The job's class, set when it was queued (never by a model).
        workspace_allows: The workspace's cloud policy is ``allowed`` (9.2).
        prompt: The whole prompt as it would be sent.
        today: The date used for the terms check.
        known_names: Names from the Owner's contacts, for the scrubber.
    """

    endpoint: Endpoint
    data_class: DataClass
    workspace_allows: bool
    prompt: str
    today: date
    known_names: tuple[str, ...] = ()


def _policy_refusal(req: Request) -> str | None:
    """Checks 1 to 4: the first that fails, or None."""
    if not req.endpoint.enabled:
        return "disabled"
    if req.data_class == "restricted":
        return "restricted"
    if req.data_class not in ("public", "internal"):
        return "unknown_class"
    if req.data_class == "internal":
        if not req.workspace_allows:
            return "internal_not_allowed"
        if req.endpoint.retention_on(req.today) != "zdr":
            return "endpoint_not_zdr"
    return None


def decide(req: Request) -> Decision:
    """Apply the checks in the module docstring, in order.

    Args:
        req: The prompt and the facts about it.

    Returns:
        The decision; ``allowed`` only when every check passed.
    """
    refusal = _policy_refusal(req)
    if refusal is not None:
        return Decision(False, refusal)
    result = scan(req.prompt, known_names=req.known_names)
    if not result.clear:
        return Decision(False, "scrubber:" + ",".join(result.kinds), result)
    return Decision(True, "ok", result)


class Transport(Protocol):
    """Posts JSON to a URL and returns the parsed JSON reply; raises on any failure."""

    def __call__(
        self, url: str, headers: Mapping[str, str], body: Mapping[str, object], timeout: float
    ) -> Mapping[str, object]:
        """Send one request.

        Args:
            url: The endpoint URL.
            headers: Request headers, including authorization.
            body: The JSON body.
            timeout: Seconds before giving up.

        Returns:
            The parsed JSON reply.
        """
        ...


@dataclass(frozen=True)
class Outcome:
    """What ran and what it returned, plus the audit record (no prompt text in it)."""

    route: Route
    text: str
    audit: dict[str, object] = field(default_factory=dict)


def _reply_text(reply: Mapping[str, object]) -> str:
    """The first choice's message content from an OpenAI-compatible reply; raises if absent."""
    choices = reply.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ValueError("reply has no choices")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content:
        raise ValueError("reply has no message content")
    if len(content) > MAX_REPLY_CHARS:
        raise ValueError("reply is too long")
    return content


def run(
    req: Request,
    *,
    job: str,
    local: Callable[[str], str],
    transport: Transport,
    api_key: Callable[[str], str],
) -> Outcome:
    """Send the prompt out when :func:`decide` allows it; otherwise, or on any failure, run locally.

    Args:
        req: The prompt and the facts about it.
        job: The job id, for the audit record.
        local: Runs the prompt on the local model and returns the text.
        transport: Sends the HTTP request (through the egress proxy in production).
        api_key: Reads a secret by name from the secrets broker.

    Returns:
        The outcome with its route and audit record.
    """
    decision = decide(req)
    endpoint = req.endpoint
    audit: dict[str, object] = {
        "job": job,
        "endpoint": endpoint.name,
        "class": req.data_class,
        "prompt_sha256": hashlib.sha256(req.prompt.encode()).hexdigest(),
        "bytes_out": 0,
        "bytes_in": 0,
        "decision": decision.reason,
        "scrub": list(decision.scrub.kinds) if decision.scrub else [],
    }
    if decision.allowed:
        body: dict[str, object] = {
            "model": endpoint.model,
            "messages": [{"role": "user", "content": req.prompt}],
        }
        if endpoint.retention_on(req.today) == "zdr":
            body["provider"] = {"zdr": True}
        try:
            key = api_key(f"egress.burst_{endpoint.name}")
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            text = _reply_text(transport(endpoint.url, headers, body, TIMEOUT_S))
        except Exception as exc:  # noqa: BLE001 - every failure falls back to local
            audit["burst_error"] = type(exc).__name__
        else:
            audit["bytes_out"] = len(json.dumps(body).encode())
            audit["bytes_in"] = len(text.encode())
            return Outcome("burst", text, {**audit, "route": "burst"})
    return Outcome("local", local(req.prompt), {**audit, "route": "local"})
