"""The external_free_burst adapter (spec v2 §4.4, decision 251): gating, fallback and audit."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date, timedelta
from typing import cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.inference.burst import (
    MAX_REPLY_CHARS,
    TERMS_MAX_AGE_DAYS,
    DataClass,
    Endpoint,
    Outcome,
    Request,
    Retention,
    decide,
    run,
)

TODAY = date(2026, 12, 17)
ZDR = Endpoint(
    name="free1",
    url="https://burst.test/v1/chat/completions",
    model="coder-free",
    retention="zdr",
    terms_url="https://burst.test/terms",
    terms_checked=TODAY - timedelta(days=10),
    enabled=True,
)
CLEAN = "Refactor this function:\ndef add(a, b):\n    return a + b\n"
SECRET = CLEAN + "\nGITHUB_TOKEN=ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789\n"


class FakeTransport:
    """Records each request; replies with ``reply`` or raises ``error``."""

    def __init__(
        self, reply: Mapping[str, object] | None = None, error: Exception | None = None
    ) -> None:
        """Reply with ``reply``, or raise ``error`` when it is set."""
        self.reply = reply or {"choices": [{"message": {"content": "def add(a, b): return a + b"}}]}
        self.error = error
        self.calls: list[tuple[str, Mapping[str, str], Mapping[str, object], float]] = []

    def __call__(
        self, url: str, headers: Mapping[str, str], body: Mapping[str, object], timeout: float
    ) -> Mapping[str, object]:
        """Record the request, then reply or raise."""
        self.calls.append((url, headers, body, timeout))
        if self.error:
            raise self.error
        return self.reply


def _req(
    endpoint: Endpoint,
    data_class: str,
    prompt: str,
    allows: bool = False,
    names: tuple[str, ...] = (),
) -> Request:
    return Request(endpoint, cast(DataClass, data_class), allows, prompt, TODAY, names)


def _run(
    endpoint: Endpoint, data_class: str, prompt: str, transport: FakeTransport, allows: bool = False
) -> Outcome:
    return run(
        _req(endpoint, data_class, prompt, allows),
        job="j1",
        local=lambda p: "LOCAL",
        transport=transport,
        api_key=lambda name: "k-" + name,
    )


@pytest.mark.parametrize(
    ("endpoint", "data_class", "allows", "prompt", "reason"),
    [
        (replace(ZDR, enabled=False), "public", True, CLEAN, "disabled"),
        (ZDR, "restricted", True, CLEAN, "restricted"),
        (ZDR, "internal", False, CLEAN, "internal_not_allowed"),
        (replace(ZDR, retention="unknown"), "internal", True, CLEAN, "endpoint_not_zdr"),
        (replace(ZDR, terms_checked=None), "internal", True, CLEAN, "endpoint_not_zdr"),
        (ZDR, "public", True, SECRET, "scrubber:assigned_secret,github_token"),
        (ZDR, "secret", True, CLEAN, "unknown_class"),
        (ZDR, "public", False, CLEAN, "ok"),
        (replace(ZDR, retention="unknown"), "public", False, CLEAN, "ok"),
        (ZDR, "internal", True, CLEAN, "ok"),
    ],
)
def test_decide_reasons(
    endpoint: Endpoint, data_class: str, allows: bool, prompt: str, reason: str
) -> None:
    """Each check refuses with its own reason, in the documented order."""
    decision = decide(_req(endpoint, data_class, prompt, allows))
    assert decision.reason == reason
    assert decision.allowed == (reason == "ok")


def test_terms_go_stale_after_max_age() -> None:
    """Terms read more than TERMS_MAX_AGE_DAYS ago count as unknown retention."""
    fresh = replace(ZDR, terms_checked=TODAY - timedelta(days=TERMS_MAX_AGE_DAYS))
    stale = replace(ZDR, terms_checked=TODAY - timedelta(days=TERMS_MAX_AGE_DAYS + 1))
    assert decide(_req(fresh, "internal", CLEAN, allows=True)).allowed
    assert decide(_req(stale, "internal", CLEAN, allows=True)).reason == "endpoint_not_zdr"


def test_contacts_names_block_the_call() -> None:
    """The scrubber gets the Owner's contacts' names."""
    decision = decide(_req(ZDR, "public", "Email Dana Smith the plan", names=("Dana Smith",)))
    assert decision.reason == "scrubber:known_name"


def test_allowed_call_goes_out_with_zdr_and_key() -> None:
    """An allowed call goes to the endpoint, with the broker's key and the zdr flag."""
    transport = FakeTransport()
    outcome = _run(ZDR, "public", CLEAN, transport)
    assert outcome.route == "burst"
    assert outcome.text == "def add(a, b): return a + b"
    [(url, headers, body, timeout)] = transport.calls
    assert url == ZDR.url
    assert headers["Authorization"] == "Bearer k-egress.burst_free1"
    assert body["provider"] == {"zdr": True}
    assert body["model"] == "coder-free"
    assert timeout > 0
    assert outcome.audit["route"] == "burst"
    assert cast(int, outcome.audit["bytes_out"]) > len(CLEAN)


def test_unknown_retention_sends_no_zdr_flag() -> None:
    """A public call to a non-zdr endpoint does not claim zero retention."""
    transport = FakeTransport()
    _run(replace(ZDR, retention="unknown"), "public", CLEAN, transport)
    [(_, _, body, _)] = transport.calls
    assert "provider" not in body


@pytest.mark.parametrize("prompt_class", ["restricted", "internal"])
def test_refused_call_never_touches_the_network(prompt_class: str) -> None:
    """A refused call runs locally and the transport is never called."""
    transport = FakeTransport()
    outcome = _run(ZDR, prompt_class, CLEAN, transport, allows=False)
    assert outcome.route == "local" and outcome.text == "LOCAL"
    assert transport.calls == []


@pytest.mark.parametrize(
    "transport",
    [
        FakeTransport(error=TimeoutError("timed out")),
        FakeTransport(error=ConnectionError("429 rate limited")),
        FakeTransport(reply={"choices": []}),
        FakeTransport(reply={"choices": [{"message": {"content": ""}}]}),
        FakeTransport(reply={"error": "nope"}),
        FakeTransport(reply={"choices": [{"message": {"content": "x" * (MAX_REPLY_CHARS + 1)}}]}),
    ],
)
def test_any_failure_falls_back_to_local(transport: FakeTransport) -> None:
    """Timeouts, rate limits and malformed replies run the job locally and say so."""
    outcome = _run(ZDR, "public", CLEAN, transport)
    assert outcome.route == "local" and outcome.text == "LOCAL"
    assert outcome.audit["route"] == "local"
    assert outcome.audit["decision"] == "ok"
    assert "burst_error" in outcome.audit


def test_audit_never_holds_the_prompt_or_key() -> None:
    """The audit record has a hash of the prompt and no text, key or reply."""
    for prompt in (CLEAN, SECRET):
        outcome = _run(ZDR, "public", prompt, FakeTransport())
        flat = repr(outcome.audit)
        assert "ghp_" not in flat and "return a + b" not in flat and "k-egress" not in flat
        assert len(str(outcome.audit["prompt_sha256"])) == 64


_SETTINGS = st.fixed_dictionaries(
    {
        "enabled": st.booleans(),
        "retention": st.sampled_from(["zdr", "unknown"]),
        "age": st.integers(min_value=0, max_value=400),
        "data_class": st.sampled_from(["public", "internal", "restricted"]),
        "allows": st.booleans(),
        "secret": st.booleans(),
    }
)


@settings(max_examples=200, deadline=None)
@given(case=_SETTINGS)
def test_restricted_or_secret_never_goes_out(case: dict[str, object]) -> None:
    """Whatever the settings, restricted data and scrubber hits never reach the transport."""
    age = cast(int, case["age"])
    endpoint = replace(
        ZDR,
        enabled=bool(case["enabled"]),
        retention=cast(Retention, case["retention"]),
        terms_checked=TODAY - timedelta(days=age),
    )
    transport = FakeTransport()
    secret = bool(case["secret"])
    outcome = _run(
        endpoint,
        str(case["data_class"]),
        SECRET if secret else CLEAN,
        transport,
        bool(case["allows"]),
    )
    if case["data_class"] == "restricted" or secret or not case["enabled"]:
        assert transport.calls == []
        assert outcome.route == "local"
    if case["data_class"] == "internal" and transport.calls:
        assert case["allows"] and case["retention"] == "zdr" and age <= TERMS_MAX_AGE_DAYS
