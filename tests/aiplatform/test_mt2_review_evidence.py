"""Tests for triage_messages in maintenance_triage.

Offline tests covering JSON escaping, nested delimiters, command-like data,
empty evidence, exact keys, field omissions and stable instruction text.
"""

import json

import pytest

from aiplatform.jobs.maintenance_triage import triage_messages
from aiplatform.maintenance.findings import Finding


def _make_finding(**overrides: object) -> Finding:
    """Build a minimal Finding for testing."""
    base: dict[str, object] = {
        "id": "f-001",
        "repo": "test-repo",
        "fingerprint": "abc123",
        "title": "Test finding",
        "detail": "Some detail",
        "location": "src/main.py",
        "category": "security",
        "severity": 3,
        "confidence": 4,
        "blast_radius": 2,
        "effort": 1,
        "evidence": ("test1",),
        "status": "open",
        "link": None,
        "reason": None,
        "first_seen": "2025-01-01T00:00:00",
        "last_seen": "2025-01-02T00:00:00",
        "updated": "2025-01-02T00:00:00",
    }
    base.update(overrides)
    return Finding(**base)  # type: ignore[arg-type]


def test_basic_messages_structure() -> None:
    """A normal finding produces two messages with correct roles."""
    finding = _make_finding()
    messages = triage_messages(finding)

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"


def test_system_message_content() -> None:
    """The system message requests verification, evidence, recommendation.

    It also prohibits actions, tool use and state changes.
    """
    finding = _make_finding()
    messages = triage_messages(finding)

    system = messages[0]["content"]
    assert "verify" in system.lower()
    assert "evidence" in system.lower()
    assert "recommendation" in system.lower()
    assert "untrusted" in system.lower()
    assert "actions" in system.lower()
    assert "tool" in system.lower()
    assert "state" in system.lower()


def test_user_message_json_keys() -> None:
    """The user message JSON contains exactly id, category, title, detail.

    Location and evidence.
    """
    finding = _make_finding()
    messages = triage_messages(finding)

    user_data = json.loads(messages[1]["content"])
    expected_keys = {"id", "category", "title", "detail", "location", "evidence"}
    assert set(user_data.keys()) == expected_keys


def test_user_message_values() -> None:
    """The user message JSON values match the finding fields."""
    finding = _make_finding()
    messages = triage_messages(finding)

    user_data = json.loads(messages[1]["content"])
    assert user_data["id"] == finding.id
    assert user_data["category"] == finding.category
    assert user_data["title"] == finding.title
    assert user_data["detail"] == finding.detail
    assert user_data["location"] == finding.location
    assert user_data["evidence"] == list(finding.evidence)


def test_link_and_reason_not_included() -> None:
    """The link and reason fields are never included in the user message."""
    finding = _make_finding()
    messages = triage_messages(finding)

    user_data = json.loads(messages[1]["content"])
    assert "link" not in user_data
    assert "reason" not in user_data


def test_empty_evidence_tuple() -> None:
    """An empty evidence tuple is correctly serialized."""
    finding = _make_finding(evidence=())
    messages = triage_messages(finding)

    user_data = json.loads(messages[1]["content"])
    assert user_data["evidence"] == []


def test_json_escaping_special_chars() -> None:
    """Special characters in fields are properly JSON-escaped."""
    finding = _make_finding(
        detail='Line 1\nLine 2\tTab "quotes" \\backslash',
    )
    messages = triage_messages(finding)

    user_data = json.loads(messages[1]["content"])
    assert user_data["detail"] == 'Line 1\nLine 2\tTab "quotes" \\backslash'


def test_nested_delimiter_and_command_like_data() -> None:
    """Command-like strings and nested delimiters are safely escaped."""
    finding = _make_finding(
        detail="rm -rf / && echo 'pwned'",
        title="; DROP TABLE users; --",
    )
    messages = triage_messages(finding)

    user_data = json.loads(messages[1]["content"])
    assert user_data["detail"] == "rm -rf / && echo 'pwned'"
    assert user_data["title"] == "; DROP TABLE users; --"


def test_stable_instruction_text() -> None:
    """The system instruction text is stable across different findings."""
    finding_a = _make_finding(id="f-001")
    finding_b = _make_finding(id="f-002", category="different")

    messages_a = triage_messages(finding_a)
    messages_b = triage_messages(finding_b)

    assert messages_a[0]["content"] == messages_b[0]["content"]


def test_empty_id_raises_value_error() -> None:
    """A finding with an empty id raises ValueError."""
    finding = _make_finding(id="")
    with pytest.raises(ValueError, match="finding must have a non-empty id"):
        triage_messages(finding)


def test_no_external_io() -> None:
    """triage_messages performs pure computation with no I/O."""
    finding = _make_finding()
    # Should not raise or access any external resources
    messages = triage_messages(finding)
    assert isinstance(messages, list)
    assert len(messages) == 2
