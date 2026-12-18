"""Tests for src/aiplatform/isolation/cli_config."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.isolation.cli_config import (
    CLIS,
    TOOL_SERVER,
    ConfigMismatchError,
    check,
    digest,
    generate,
)


def test_generate_opencode_exact() -> None:
    """Exact output for opencode with grants ["b", "a", "a"]."""
    result = generate(
        "opencode",
        model_endpoint="http://shim:9/v1",
        model="q",
        grants=["b", "a", "a"],
    )
    expected = (
        '{"cli":"opencode","format":1,"mcp":{"tool-server":{"grants":["a","b"]}},'
        '"model":{"endpoint":"http://shim:9/v1","name":"q"},'
        '"permissions":{"host_install":false,"listen":false,"network":false},'
        '"plugins":[],"skills":[]}\n'
    )
    assert result == expected


def test_generate_unknown_cli_raises() -> None:
    """Unknown cli raises ValueError."""
    with pytest.raises(ValueError):
        generate("unknown", model_endpoint="http://x", model="m", grants=[])


def test_generate_empty_endpoint_raises() -> None:
    """Empty endpoint raises ValueError."""
    with pytest.raises(ValueError):
        generate("opencode", model_endpoint="", model="m", grants=[])


def test_generate_empty_model_raises() -> None:
    """Empty model raises ValueError."""
    with pytest.raises(ValueError):
        generate("opencode", model_endpoint="http://x", model="", grants=[])


def test_both_clis_generate() -> None:
    """Both CLIs generate; MCP key is TOOL_SERVER; plugins/skills empty; perms False."""
    for cli in CLIS:
        text = generate(cli, model_endpoint="http://ep", model="m", grants=["x"])
        data = __import__("json").loads(text)
        assert list(data["mcp"].keys()) == [TOOL_SERVER]
        assert data["plugins"] == []
        assert data["skills"] == []
        assert data["permissions"]["host_install"] is False
        assert data["permissions"]["listen"] is False
        assert data["permissions"]["network"] is False


def test_check_returns_digest() -> None:
    """check(text, text) returns digest(text), a 64-char lower-case hex string."""
    text = generate("opencode", model_endpoint="http://ep", model="m", grants=[])
    result = check(text, text)
    expected = digest(text)
    assert result == expected
    assert len(result) == 64
    assert result == result.lower()
    assert all(c in "0123456789abcdef" for c in result)


@given(st.lists(st.sampled_from(["a.b", "c.d", "e"])))
def test_grants_order_independence(grants: list) -> None:
    """For any grants list the text is the same for the list, its reverse and its sorted copy."""
    text1 = generate("opencode", model_endpoint="http://ep", model="m", grants=grants)
    text2 = generate(
        "opencode", model_endpoint="http://ep", model="m", grants=list(reversed(grants))
    )
    text3 = generate("opencode", model_endpoint="http://ep", model="m", grants=sorted(grants))
    assert text1 == text2 == text3


@given(st.data())
def test_single_char_change_raises(data: st.DataObject) -> None:
    """Single-char change raises ConfigMismatchError with "does not start" in msg."""
    text = generate("opencode", model_endpoint="http://ep", model="m", grants=[])
    idx = data.draw(st.integers(0, len(text) - 1))
    original_char = text[idx]
    printable = (
        " !\"#$%&'()*+,-./0123456789:;<=>?@"
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_"
        "`abcdefghijklmnopqrstuvwxyz{|}~"
    )
    printable = [c for c in printable if c != original_char]
    new_char = data.draw(st.sampled_from(printable))
    modified = text[:idx] + new_char + text[idx + 1 :]
    with pytest.raises(ConfigMismatchError) as exc_info:
        check(modified, text)
    assert "does not start" in str(exc_info.value)


def test_trailing_space_raises() -> None:
    """Appending a trailing space raises ConfigMismatchError."""
    text = generate("opencode", model_endpoint="http://ep", model="m", grants=[])
    with pytest.raises(ConfigMismatchError):
        check(text + " ", text)


def test_missing_newline_raises() -> None:
    """Removing the final newline raises ConfigMismatchError."""
    text = generate("opencode", model_endpoint="http://ep", model="m", grants=[])
    with pytest.raises(ConfigMismatchError):
        check(text[:-1], text)
