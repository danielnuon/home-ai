"""Fuzz tests for the persona file parser (spec v2 §6)."""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.personas import PersonaError, parse
from aiplatform.tool_server.identity import PROFILES

VALID = Path("personas/po-9-ledger.md").read_text()


def test_parse_valid_sanity() -> None:
    """parse(VALID) works."""
    result = parse(VALID)
    assert result.id == "po-9-ledger"
    assert result.name == "Ledger"
    assert result.profile == "P17"
    assert result.burst is False


@given(st.text(max_size=400))
def test_parse_random_text_returns_or_raises(text: str) -> None:
    """parse(text) returns or raises PersonaError only."""
    try:
        result = parse(text)
        assert isinstance(result, type(parse(VALID)))
    except PersonaError:
        pass


@given(st.text(max_size=60))
def test_parse_replaces_grants_returns_or_raises(text: str) -> None:
    """Replacing grants: line value in VALID with text returns or raises PersonaError only."""
    lines = VALID.split("\n")
    grants_idx = next(i for i, line in enumerate(lines) if line.startswith("grants:"))
    lines[grants_idx] = f"grants: [{text}]"
    modified = "\n".join(lines)
    try:
        result = parse(modified)
        assert result.grants.issubset(PROFILES["P17"].tools)
    except PersonaError:
        pass


def test_burst_true_with_restricted_raises() -> None:
    """Adding burst: true to a persona whose class_max is restricted raises PersonaError."""
    lines = VALID.split("\n")
    class_max_idx = next(i for i, line in enumerate(lines) if line.startswith("class_max:"))
    lines[class_max_idx] = "class_max: restricted"
    burst_idx = next(i for i, line in enumerate(lines) if line.startswith("burst:"))
    lines[burst_idx] = "burst: true"
    modified = "\n".join(lines)
    with pytest.raises(PersonaError):
        parse(modified)


def test_context_cap_boundaries() -> None:
    """context_cap values 1023 and 131073 raise; 1024 and 131072 parse."""
    lines = VALID.split("\n")
    # Insert context_cap line after model_family
    model_idx = next(i for i, line in enumerate(lines) if line.startswith("model_family:"))
    lines.insert(model_idx + 1, "context_cap: 1024")
    cap_idx = next(i for i, line in enumerate(lines) if line.startswith("context_cap:"))

    for cap_val, should_raise in [(1023, True), (131073, True), (1024, False), (131072, False)]:
        lines[cap_idx] = f"context_cap: {cap_val}"
        modified = "\n".join(lines)
        if should_raise:
            with pytest.raises(PersonaError):
                parse(modified)
        else:
            result = parse(modified)
            assert result.context_cap == cap_val


def test_repeated_key_raises() -> None:
    """A repeated key raises PersonaError."""
    lines = VALID.split("\n")
    id_idx = next(i for i, line in enumerate(lines) if line.startswith("id:"))
    lines.insert(id_idx + 1, "id: duplicate-id")
    modified = "\n".join(lines)
    with pytest.raises(PersonaError):
        parse(modified)
