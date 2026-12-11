"""Hypothesis property tests for normalize and recipients in outbound module."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.outbound import Entry, OutboundError

ADDRESSES = st.sampled_from(["a@example.org", "b@example.org", "c@example.net", "+14155550100"])
KINDS = st.sampled_from(outbound.KINDS)
PRINCIPALS = st.sampled_from(["owner", "mom", "dad"])


def entry(address: str, principal: str, kinds: frozenset[str]) -> Entry:
    """An allowlist entry."""
    return Entry(address, "Name", "home", principal, kinds)


@given(st.text())
@settings(max_examples=300)
def test_normalize_returns_none_or_ascii_idempotent_string(text: str) -> None:
    """Normalize of any st.text() returns None or an ascii idempotent string."""
    result = outbound.normalize(text)
    if result is None:
        return
    assert isinstance(result, str)
    assert result.isascii()
    assert outbound.normalize(result) == result


@given(st.text())
@settings(max_examples=300)
def test_normalize_no_forbidden_chars(text: str) -> None:
    """Normalize never returns a value containing whitespace, <, >, comma, semicolon or quote."""
    result = outbound.normalize(text)
    if result is None:
        return
    assert " " not in result
    assert "\t" not in result
    assert "\n" not in result
    assert "\r" not in result
    assert "<" not in result
    assert ">" not in result
    assert "," not in result
    assert ";" not in result
    assert '"' not in result


@given(
    st.sampled_from(["to", "cc", "bcc", "kind"]),
    st.dictionaries(
        st.sampled_from(["to", "cc", "bcc", "kind"]),
        st.lists(st.text(), max_size=3),
    ),
)
@settings(max_examples=300)
def test_recipients_returns_tuple_or_raises_outbound_error(
    tool: str, args: dict[str, list[str]]
) -> None:
    """Recipients for any mail.send args returns a tuple or raises OutboundError."""
    try:
        result = outbound.recipients("mail.send", args)
        assert isinstance(result, tuple)
    except OutboundError:
        pass


@given(
    st.dictionaries(
        st.sampled_from(["to", "cc", "bcc"]),
        st.lists(st.text(), max_size=3),
    ),
)
@settings(max_examples=300)
def test_recipients_deduplicates_across_to_and_cc(args: dict[str, list[str]]) -> None:
    """Duplicate recipients across to and cc count once in recipients output."""
    try:
        result = outbound.recipients("mail.send", args)
        assert len(result) == len(set(result))
    except OutboundError:
        pass
