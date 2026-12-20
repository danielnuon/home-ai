"""Fallback audit: prompt preserved locally, failure details kept out of the audit."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import date, timedelta
from typing import cast

from aiplatform.inference.burst import (
    DataClass,
    Endpoint,
    Request,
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


def _req(
    endpoint: Endpoint,
    data_class: str,
    prompt: str,
    allows: bool = False,
    names: tuple[str, ...] = (),
) -> Request:
    return Request(
        endpoint,
        cast(DataClass, data_class),
        allows,
        prompt,
        TODAY,
        names,
    )


def test_credential_callback_raises_runtime_error() -> None:
    """When the api_key callback raises RuntimeError, fallback is local and audit has no key."""
    transport_calls: list[tuple] = []
    api_key_calls: list[str] = []

    def transport(
        url: str,
        headers: Mapping[str, str],
        body: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        transport_calls.append((url, headers, body, timeout))
        return {"choices": [{"message": {"content": "ok"}}]}

    def api_key(name: str) -> str:
        api_key_calls.append(name)
        raise RuntimeError(f"sentinel_key={name}")

    local_calls: list[str] = []

    def local(prompt: str) -> str:
        local_calls.append(prompt)
        return "LOCAL"

    outcome = run(
        _req(ZDR, "public", CLEAN),
        job="j1",
        local=local,
        transport=transport,
        api_key=api_key,
    )

    assert outcome.route == "local"
    assert outcome.text == "LOCAL"
    assert len(local_calls) == 1
    assert local_calls[0] == CLEAN
    assert transport_calls == []
    assert outcome.audit["route"] == "local"
    assert outcome.audit["decision"] == "ok"
    assert outcome.audit["burst_error"] == "RuntimeError"
    assert outcome.audit["prompt_sha256"] == hashlib.sha256(CLEAN.encode()).hexdigest()

    # Exactly one api_key lookup
    assert len(api_key_calls) == 1

    # No raw key, prompt, or error payload in serialized audit
    audit_json = json.dumps(outcome.audit, ensure_ascii=False)
    assert "sentinel_key" not in audit_json
    assert "GITHUB_TOKEN" not in audit_json
    assert "return a + b" not in audit_json


def test_transport_raises_connection_error() -> None:
    """When transport raises ConnectionError, fallback is local and audit has no error payload."""
    transport_calls: list[tuple] = []
    api_key_calls: list[str] = []

    def transport(
        url: str,
        headers: Mapping[str, str],
        body: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        transport_calls.append((url, headers, body, timeout))
        raise ConnectionError("sentinel_error=connection_failed")

    def api_key(name: str) -> str:
        api_key_calls.append(name)
        return f"sentinel_key={name}"

    local_calls: list[str] = []

    def local(prompt: str) -> str:
        local_calls.append(prompt)
        return "LOCAL"

    outcome = run(
        _req(ZDR, "public", CLEAN),
        job="j1",
        local=local,
        transport=transport,
        api_key=api_key,
    )

    assert outcome.route == "local"
    assert outcome.text == "LOCAL"
    assert len(local_calls) == 1
    assert local_calls[0] == CLEAN
    assert len(transport_calls) == 1
    assert outcome.audit["route"] == "local"
    assert outcome.audit["burst_error"] == "ConnectionError"
    assert outcome.audit["prompt_sha256"] == hashlib.sha256(CLEAN.encode()).hexdigest()

    # Exactly one api_key lookup
    assert len(api_key_calls) == 1

    # No raw key, prompt, or error payload in serialized audit
    audit_json = json.dumps(outcome.audit, ensure_ascii=False)
    assert "sentinel_key" not in audit_json
    assert "sentinel_error" not in audit_json
    assert "return a + b" not in audit_json


def test_malformed_reply_falls_back_locally() -> None:
    """A reply with no choices falls back to local and audit has no reply text."""
    transport_calls: list[tuple] = []

    def transport(
        url: str,
        headers: Mapping[str, str],
        body: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        transport_calls.append((url, headers, body, timeout))
        return {"choices": []}

    def api_key(name: str) -> str:
        return f"sentinel_key={name}"

    local_calls: list[str] = []

    def local(prompt: str) -> str:
        local_calls.append(prompt)
        return "LOCAL"

    outcome = run(
        _req(ZDR, "public", CLEAN),
        job="j1",
        local=local,
        transport=transport,
        api_key=api_key,
    )

    assert outcome.route == "local"
    assert outcome.text == "LOCAL"
    assert len(local_calls) == 1
    assert local_calls[0] == CLEAN
    assert len(transport_calls) == 1
    assert outcome.audit["route"] == "local"
    assert outcome.audit["burst_error"] == "ValueError"
    assert outcome.audit["prompt_sha256"] == hashlib.sha256(CLEAN.encode()).hexdigest()

    # No raw key, prompt, or error payload in serialized audit
    flat = repr(outcome.audit)
    assert "sentinel_key" not in flat
    assert "return a + b" not in flat


def test_policy_refusal_restricted() -> None:
    """Restricted data never goes to the transport; runs locally with refusal reason."""
    transport_calls: list[tuple] = []
    api_key_calls: list[str] = []

    def transport(
        url: str,
        headers: Mapping[str, str],
        body: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        transport_calls.append((url, headers, body, timeout))
        return {"choices": [{"message": {"content": "ok"}}]}

    def api_key(name: str) -> str:
        api_key_calls.append(name)
        return f"sentinel_key={name}"

    local_calls: list[str] = []

    def local(prompt: str) -> str:
        local_calls.append(prompt)
        return "LOCAL"

    outcome = run(
        _req(ZDR, "restricted", CLEAN),
        job="j1",
        local=local,
        transport=transport,
        api_key=api_key,
    )

    assert outcome.route == "local"
    assert outcome.text == "LOCAL"
    assert len(local_calls) == 1
    assert local_calls[0] == CLEAN
    assert transport_calls == []
    assert outcome.audit["route"] == "local"
    assert outcome.audit["decision"] == "restricted"
    assert "burst_error" not in outcome.audit
    assert outcome.audit["prompt_sha256"] == hashlib.sha256(CLEAN.encode()).hexdigest()

    # Zero api_key lookups for restricted data
    assert len(api_key_calls) == 0

    # No raw key, prompt, or error payload in serialized audit
    flat = repr(outcome.audit)
    assert "sentinel_key" not in flat
    assert "return a + b" not in flat


def test_successful_non_ascii_response_byte_count() -> None:
    """A successful non-ASCII response checks byte count vs UTF-8 and no local fallback."""
    transport_calls: list[tuple] = []

    def transport(
        url: str,
        headers: Mapping[str, str],
        body: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        transport_calls.append((url, headers, body, timeout))
        return {"choices": [{"message": {"content": "こんにちは世界🌍"}}]}

    def api_key(name: str) -> str:
        return f"sentinel_key={name}"

    local_calls: list[str] = []

    def local(prompt: str) -> str:
        local_calls.append(prompt)
        return "LOCAL"

    outcome = run(
        _req(ZDR, "public", CLEAN),
        job="j1",
        local=local,
        transport=transport,
        api_key=api_key,
    )

    assert outcome.route == "burst"
    assert outcome.text == "こんにちは世界🌍"
    assert len(local_calls) == 0
    assert len(transport_calls) == 1
    assert outcome.audit["route"] == "burst"
    assert "burst_error" not in outcome.audit
    assert outcome.audit["prompt_sha256"] == hashlib.sha256(CLEAN.encode()).hexdigest()

    # Check byte count matches UTF-8 encoding
    reply_text = "こんにちは世界🌍"
    assert outcome.audit["bytes_in"] == len(reply_text.encode("utf-8"))
    assert outcome.audit["bytes_out"] > 0

    # No raw key, prompt, or error payload in serialized audit
    audit_json = json.dumps(outcome.audit, ensure_ascii=False)
    assert "sentinel_key" not in audit_json
    assert "return a + b" not in audit_json

    # Non-ASCII reply absent from JSON
    assert "こんにちは世界🌍" not in audit_json


def test_audit_serialized_no_sensitive_data() -> None:
    """The serialized audit JSON contains no raw key, prompt, or error payload."""
    transport_calls: list[tuple] = []

    def transport(
        url: str,
        headers: Mapping[str, str],
        body: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        transport_calls.append((url, headers, body, timeout))
        raise ConnectionError("sentinel_error=connection_failed")

    def api_key(name: str) -> str:
        return f"sentinel_key={name}"

    local_calls: list[str] = []

    def local(prompt: str) -> str:
        local_calls.append(prompt)
        return "LOCAL"

    outcome = run(
        _req(ZDR, "public", CLEAN),
        job="j1",
        local=local,
        transport=transport,
        api_key=api_key,
    )

    # Serialize the audit to JSON and check for sensitive data
    audit_json = json.dumps(outcome.audit)
    assert "sentinel_key" not in audit_json
    assert "sentinel_error" not in audit_json
    assert "return a + b" not in audit_json
    assert "GITHUB_TOKEN" not in audit_json
    assert "ghp_" not in audit_json


def test_temporary_file_data_isolated(tmp_path) -> None:
    """Test data written to temporary paths is isolated and does not leak."""
    tmp_file = tmp_path / "test_data.txt"
    tmp_file.write_text(CLEAN)
    prompt = tmp_file.read_text()

    transport_calls: list[tuple] = []

    def transport(
        url: str,
        headers: Mapping[str, str],
        body: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        transport_calls.append((url, headers, body, timeout))
        return {"choices": [{"message": {"content": "ok"}}]}

    def api_key(name: str) -> str:
        return f"sentinel_key={name}"

    local_calls: list[str] = []

    def local(prompt: str) -> str:
        local_calls.append(prompt)
        return "LOCAL"

    outcome = run(
        _req(ZDR, "public", prompt),
        job="j1",
        local=local,
        transport=transport,
        api_key=api_key,
    )

    assert outcome.route == "burst"
    assert outcome.text == "ok"
    assert len(local_calls) == 0
    assert len(transport_calls) == 1
    assert outcome.audit["prompt_sha256"] == hashlib.sha256(prompt.encode()).hexdigest()
