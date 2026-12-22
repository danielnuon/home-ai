"""Cover nested tool metadata and absent prompt content in routing.

Tests that Router.route handles tool descriptions and parameters containing
sensitive email addresses, absent payloads, empty Payloads, and whitespace-only
messages while keeping ledger records free of any real content.
"""

from pathlib import Path

import pytest

from aiplatform.inference.ledger import Ledger
from aiplatform.inference.router import CloudContext, Payload, Request
from tests.aiplatform.test_inference_worker_router import _router

EMAIL = "tester@mailbox.test"


@pytest.fixture
def ledger(tmp_path: Path) -> Ledger:
    """A fresh ledger.db."""
    led = Ledger(tmp_path / "ledger.db")
    yield led
    led.close()


def _make_tools_with_email() -> tuple[dict[str, object], ...]:
    """Tools whose description and parameter names contain the planted email."""
    return (
        {
            "type": "function",
            "function": {
                "name": "find",
                "description": f"Search for {EMAIL} in the database",
                "parameters": {
                    "type": "object",
                    "properties": {
                        f"contact_{EMAIL}": {"type": "string"},
                    },
                },
            },
        },
    )


def _make_clean_tools() -> tuple[dict[str, object], ...]:
    """Harmless tools with innocent words."""
    return (
        {
            "type": "function",
            "function": {
                "name": "find",
                "description": "Search for items in the database",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                    },
                },
            },
        },
    )


def test_tool_email_in_description_yields_rule_5_and_local(ledger: Ledger) -> None:
    """Nested tool description containing the email yields rule 5 and serves locally."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, False, True, True, True),
    )
    payload = Payload(
        messages=({"role": "user", "content": "hello"},),
        tools=_make_tools_with_email(),
    )
    records = router.route(request, payload)
    assert len(records) == 1
    rec = records[0]
    assert rec.cloud_refused_rule == 5
    assert rec.local_or_cloud == "local"
    calls = ledger.calls()
    assert len(calls) == 1
    assert EMAIL not in str(calls[0])


def test_tool_email_in_parameter_names_yields_rule_5_and_local(ledger: Ledger) -> None:
    """Tool parameter names containing the email yields rule 5 and serves locally."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, False, True, True, True),
    )
    payload = Payload(
        messages=({"role": "user", "content": "hello"},),
        tools=_make_tools_with_email(),
    )
    records = router.route(request, payload)
    assert len(records) == 1
    rec = records[0]
    assert rec.cloud_refused_rule == 5
    assert rec.local_or_cloud == "local"
    calls = ledger.calls()
    assert len(calls) == 1
    assert EMAIL not in str(calls[0])


def test_email_only_as_property_key(ledger: Ledger) -> None:
    """Email only as a property key yields rule 5 and serves locally."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, False, True, True, True),
    )
    payload = Payload(
        messages=({"role": "user", "content": "hello"},),
        tools=(
            {
                "type": "function",
                "function": {
                    "name": "find",
                    "description": "Search for items in the database",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            EMAIL: {"type": "string"},
                        },
                    },
                },
            },
        ),
    )
    records = router.route(request, payload)
    assert len(records) == 1
    rec = records[0]
    assert rec.cloud_refused_rule == 5
    assert rec.local_or_cloud == "local"
    calls = ledger.calls()
    assert len(calls) == 1
    assert EMAIL not in str(calls[0])


def test_absent_payload_yields_rule_5_and_local(ledger: Ledger) -> None:
    """An absent payload yields rule 5 and serves locally."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, False, True, True, True),
    )
    records = router.route(request)
    assert len(records) == 1
    rec = records[0]
    assert rec.cloud_refused_rule == 5
    assert rec.local_or_cloud == "local"
    calls = ledger.calls()
    assert len(calls) == 1
    assert EMAIL not in str(calls[0])


def test_empty_payload_yields_rule_5_and_local(ledger: Ledger) -> None:
    """An empty Payload() yields rule 5 and serves locally."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, False, True, True, True),
    )
    payload = Payload()
    records = router.route(request, payload)
    assert len(records) == 1
    rec = records[0]
    assert rec.cloud_refused_rule == 5
    assert rec.local_or_cloud == "local"
    calls = ledger.calls()
    assert len(calls) == 1
    assert EMAIL not in str(calls[0])


def test_whitespace_only_message_yields_rule_5_and_local(ledger: Ledger) -> None:
    """A whitespace-only user message yields rule 5 and serves locally."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, False, True, True, True),
    )
    payload = Payload(
        messages=({"role": "user", "content": "   \t\n  "},),
    )
    records = router.route(request, payload)
    assert len(records) == 1
    rec = records[0]
    assert rec.cloud_refused_rule == 5
    assert rec.local_or_cloud == "local"
    calls = ledger.calls()
    assert len(calls) == 1
    assert EMAIL not in str(calls[0])


def test_clean_tools_yields_rule_none_and_local(ledger: Ledger) -> None:
    """Harmless tools with innocent words yield rule None and serve locally."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, False, True, True, True),
    )
    payload = Payload(
        messages=({"role": "user", "content": "hello"},),
        tools=_make_clean_tools(),
    )
    records = router.route(request, payload)
    assert len(records) == 1
    rec = records[0]
    assert rec.cloud_refused_rule is None
    assert rec.local_or_cloud == "local"
    calls = ledger.calls()
    assert len(calls) == 1
    assert EMAIL not in str(calls[0])
