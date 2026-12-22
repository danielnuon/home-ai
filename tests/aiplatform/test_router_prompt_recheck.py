"""Check a prior clear flag cannot bypass scanning the actual prompt.

Tests that Router.route scans the actual prompt content for PII even when
cloud_refused_rule is None (pii_clear was True in metadata).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from aiplatform.inference.ledger import Ledger
from aiplatform.inference.router import CloudContext, Payload, Request
from tests.aiplatform.test_inference_worker_router import _router


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    """A fresh ledger.db."""
    led = Ledger(tmp_path / "ledger.db")
    yield led
    led.close()


# Harmless public sentence (rule None)
HARMLESS = "The sky is blue and the grass is green."

# Email address (rule 5)
EMAIL = "sample@mailbox.test"

# Ordinary sentence (first message)
SENTENCE = "Hello, how are you today?"


@pytest.mark.parametrize(
    "messages,expected_rule",
    [
        (({"role": "user", "content": HARMLESS},), None),
        (({"role": "user", "content": EMAIL},), 5),
        (
            (
                {"role": "user", "content": SENTENCE},
                {"role": "user", "content": EMAIL},
            ),
            5,
        ),
    ],
)
def test_harmless_public_sentence_does_not_bypass_scanning(
    ledger: Ledger, messages: tuple[dict[str, str], ...], expected_rule: int | None
) -> None:
    """A harmless public sentence, an email, and a sentence with an email are scanned."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, False, True, True, True),
    )
    payload = Payload(messages=messages)
    router.route(request, payload)
    last = ledger.calls()[-1]
    assert last["cloud_refused_rule"] == expected_rule
    assert last["local_or_cloud"] == "local"
    calls_repr = repr(ledger.calls())
    for msg in messages:
        assert msg["content"] not in calls_repr
    if expected_rule == 5:
        assert EMAIL not in calls_repr


def test_dirty_payload_cloud_context_allows_rule_1(ledger: Ledger) -> None:
    """A dirty payload with CloudContext() requires rule 1."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(),
    )
    payload = Payload(
        messages=({"role": "user", "content": "Hello, my api_key=sk-test-0123456789abcdef0123"},)
    )
    router.route(request, payload)
    last = ledger.calls()[-1]
    assert last["cloud_refused_rule"] == 1
    assert last["local_or_cloud"] == "local"


def test_dirty_payload_cloud_context_all_true_rule_2(ledger: Ledger) -> None:
    """A dirty payload with CloudContext(True,True,True,True,True) requires rule 2."""
    router = _router(ledger)
    request = Request(
        "Atlas",
        prompt_tokens=300,
        cloud=CloudContext(True, True, True, True, True),
    )
    payload = Payload(
        messages=({"role": "user", "content": "Hello, my api_key=sk-test-0123456789abcdef0123"},)
    )
    router.route(request, payload)
    last = ledger.calls()[-1]
    assert last["cloud_refused_rule"] == 2
    assert last["local_or_cloud"] == "local"
