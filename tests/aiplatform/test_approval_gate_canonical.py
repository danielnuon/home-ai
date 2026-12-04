"""Canonical JSON and the action/token hashes (spec 11.3)."""

import hashlib

import pytest

from aiplatform.approval_gate.canonical import action_hash, canonical_json, token_hash


def test_canonical_json_sorts_keys_and_removes_spaces() -> None:
    """Spec 11.3: keys are sorted at every nesting level and there are no spaces."""
    result = canonical_json({"b": 1, "a": {"d": 2, "c": 3}})
    assert result == b'{"a":{"c":3,"d":2},"b":1}'


def test_canonical_json_keeps_non_ascii_as_utf8() -> None:
    r"""Spec 11.3: non-ASCII text stays as UTF-8 bytes, not \u escapes."""
    result = canonical_json({"word": "café"})
    # UTF-8 encoding of é is \xc3\xa9, not the JSON \u escape
    assert result == b'{"word":"caf\xc3\xa9"}'


@pytest.mark.parametrize(
    "bad_value",
    [float("nan"), float("inf"), float("-inf")],
    ids=["nan", "inf", "-inf"],
)
def test_canonical_json_rejects_nan_and_inf(bad_value: float) -> None:
    """Spec 11.3: NaN and infinity raise ValueError."""
    with pytest.raises(ValueError):
        canonical_json(bad_value)


def test_action_hash_same_for_reordered_keys() -> None:
    """Spec 11.3: two dicts with the same content but different key order produce the same hash."""
    a = {"b": 1, "a": 2}
    b = {"a": 2, "b": 1}
    assert action_hash(a) == action_hash(b)


def test_action_hash_differs_when_value_changes() -> None:
    """Spec 11.3: changing an argument value changes the hash."""
    a = {"x": 1}
    b = {"x": 2}
    assert action_hash(a) != action_hash(b)


def test_action_hash_is_64_lowercase_hex() -> None:
    """Spec 11.3: the hash is exactly 64 lowercase hexadecimal characters."""
    h = action_hash({"key": "value"})
    assert len(h) == 64
    assert h == h.lower()
    int(h, 16)  # raises ValueError if not valid hex


def test_token_hash_matches_sha256() -> None:
    """Spec 11.3: token_hash equals hashlib.sha256(token.encode()).hexdigest()."""
    token = "my-secret-token"
    assert token_hash(token) == hashlib.sha256(token.encode()).hexdigest()


def test_token_hash_never_equals_token() -> None:
    """Spec 11.3: the hash is never the same as the original token."""
    token = "my-secret-token"
    assert token_hash(token) != token
