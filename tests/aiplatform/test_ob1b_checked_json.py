"""Tests for _no_repeats and _checked_json in scripts/local-coder/outbox.py."""

import json
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import outbox  # noqa: E402

BOTH = frozenset({"version", "digest"})
ONE = frozenset({"version"})


class TestNoRepeats:
    """Tests for _no_repeats."""

    def test_basic(self):
        """Basic conversion of pairs to dict."""
        pairs = [("a", 1), ("b", 2)]
        result = outbox._no_repeats(pairs)
        assert result == {"a": 1, "b": 2}

    def test_empty(self):
        """Empty pairs returns empty dict."""
        assert outbox._no_repeats([]) == {}

    def test_repeated_key_raises(self):
        """Repeated key raises ValueError."""
        pairs = [("a", 1), ("a", 2)]
        with pytest.raises(ValueError, match="repeated key"):
            outbox._no_repeats(pairs)

    def test_repeated_same_value_raises(self):
        """Repeated key with same value raises ValueError."""
        pairs = [("a", 1), ("a", 1)]
        with pytest.raises(ValueError, match="repeated key"):
            outbox._no_repeats(pairs)


class TestCheckedJson:
    """Tests for _checked_json."""

    def test_valid_both(self, tmp_path):
        """Valid JSON with both keys returns compact sorted form."""
        digest = "a" * 64
        data = {"version": 1, "digest": digest}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        result = outbox._checked_json(text, BOTH)
        expected = json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"
        assert result == expected

    def test_valid_one(self, tmp_path):
        """Valid JSON with one key returns compact sorted form."""
        data = {"version": 1}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        result = outbox._checked_json(text, ONE)
        expected = json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"
        assert result == expected

    def test_version_2_raises(self):
        """Version 2 raises wrong version."""
        data = {"version": 2, "digest": "a" * 64}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong version"):
            outbox._checked_json(text, BOTH)

    def test_version_true_raises(self):
        """Version True raises wrong version."""
        data = {"version": True, "digest": "a" * 64}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong version"):
            outbox._checked_json(text, BOTH)

    def test_version_float_raises(self):
        """Version 1.0 raises wrong version."""
        data = {"version": 1.0, "digest": "a" * 64}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong version"):
            outbox._checked_json(text, BOTH)

    def test_version_string_raises(self):
        """Version "1" raises wrong version."""
        data = {"version": "1", "digest": "a" * 64}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong version"):
            outbox._checked_json(text, BOTH)

    def test_missing_key_raises(self):
        """Missing key raises wrong fields."""
        data = {"digest": "a" * 64}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong fields"):
            outbox._checked_json(text, BOTH)

    def test_extra_key_raises(self):
        """Extra key raises wrong fields."""
        data = {"version": 1, "digest": "a" * 64, "extra": 1}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong fields"):
            outbox._checked_json(text, BOTH)

    def test_digest_63_digits_raises(self):
        """Digest of 63 digits raises wrong digest."""
        data = {"version": 1, "digest": "a" * 63}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong digest"):
            outbox._checked_json(text, BOTH)

    def test_digest_uppercase_raises(self):
        """Digest in uppercase raises wrong digest."""
        data = {"version": 1, "digest": "A" * 64}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong digest"):
            outbox._checked_json(text, BOTH)

    def test_digest_ends_with_newline_raises(self):
        """Digest ending with newline raises wrong digest."""
        data = {"version": 1, "digest": "a" * 63 + "\n"}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong digest"):
            outbox._checked_json(text, BOTH)

    def test_digest_5_raises(self):
        """Digest of 5 raises wrong digest."""
        data = {"version": 1, "digest": "5"}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError, match="wrong digest"):
            outbox._checked_json(text, BOTH)

    def test_list_raises(self):
        """A list raises wrong fields."""
        text = "[1, 2, 3]"
        with pytest.raises(ValueError, match="wrong fields"):
            outbox._checked_json(text, BOTH)

    def test_null_raises(self):
        """Null raises wrong fields."""
        text = "null"
        with pytest.raises(ValueError, match="wrong fields"):
            outbox._checked_json(text, BOTH)

    def test_repeated_digest_key_raises(self):
        """Repeated digest key raises ValueError."""
        text = '{"digest": "a", "version": 1, "digest": "b"}'
        with pytest.raises(ValueError, match="repeated key"):
            outbox._checked_json(text, BOTH)

    def test_repeated_digest_same_value_raises(self):
        """Repeated digest with same value raises ValueError."""
        text = '{"digest": "a", "version": 1, "digest": "a"}'
        with pytest.raises(ValueError, match="repeated key"):
            outbox._checked_json(text, BOTH)

    def test_50000_brackets_raises_value_error(self):
        """50,000 brackets raise ValueError, not RecursionError."""
        text = "[" * 50000
        with pytest.raises(ValueError, match="not valid JSON"):
            outbox._checked_json(text, BOTH)

    def test_marker_word_in_message(self):
        """Marker-word in message is not in the error message."""
        data = {"version": 1, "marker-word": 2}
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        with pytest.raises(ValueError) as exc_info:
            outbox._checked_json(text, BOTH)
        assert "marker-word" not in str(exc_info.value)
        assert type(exc_info.value) is ValueError

    def test_bad_json_suppresses_context(self):
        """Bad JSON has __suppress_context__ True."""
        text = "{bad json"
        with pytest.raises(ValueError) as exc_info:
            outbox._checked_json(text, BOTH)
        assert exc_info.value.__suppress_context__ is True
        assert type(exc_info.value) is ValueError
