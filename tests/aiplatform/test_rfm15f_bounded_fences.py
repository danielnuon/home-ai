"""Tests for bounded fence handling in parse_verdict."""

import json

import pytest

from aiplatform.jobs.triage_reply import parse_verdict

_VALID_OBJ: str = json.dumps({"real": True, "failing_test": "", "recommendation": "fix it"})


def test_unfinished_json_fence_with_9900_spaces_and_x_raises() -> None:
    """An unfinished three-backtick json fence followed by 9900 spaces then x raises ValueError."""
    spaces = " " * 9900
    reply = f"```json\n{spaces}x"
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_whitespace_padded_plain_fence_parses() -> None:
    """A whitespace-padded plain code fence around a genuine object parses."""
    recommendation = "use `assert` and `pytest.raises`"
    obj = json.dumps({"real": True, "failing_test": "", "recommendation": recommendation})
    reply = f"```\n{obj}\n```"
    result = parse_verdict(reply)
    assert result.real is True
    assert result.failing_test == ""
    assert result.recommendation == recommendation


def test_lowercase_json_fence_parses() -> None:
    """A lowercase json fence around a genuine object parses."""
    obj = json.dumps({"real": True, "failing_test": "", "recommendation": "fix it"})
    reply = f"```json\n{obj}\n```"
    result = parse_verdict(reply)
    assert result.real is True
    assert result.failing_test == ""
    assert result.recommendation == "fix it"


def test_two_fenced_objects_raises() -> None:
    """A valid fenced object plus another fenced object raises ValueError."""
    obj = json.dumps({"real": True, "failing_test": "", "recommendation": "fix it"})
    reply = f"```\n{obj}\n```\n```\n{obj}\n```"
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_fenced_object_followed_by_commentary_raises() -> None:
    """A valid fenced object followed by commentary raises ValueError."""
    obj = json.dumps({"real": True, "failing_test": "", "recommendation": "fix it"})
    reply = f"```\n{obj}\n```\nThis is commentary."
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_exact_fences_without_whitespace_parses() -> None:
    """Three backticks immediately followed by _VALID_OBJ and three closing backticks parses."""
    reply = f"```{_VALID_OBJ}```"
    result = parse_verdict(reply)
    assert result.real is True
    assert result.failing_test == ""
    assert result.recommendation == "fix it"


def test_opening_exclamation_marks_raises() -> None:
    """Replacing the opening three backticks with !!! raises ValueError."""
    reply = f"!!!{_VALID_OBJ}```"
    with pytest.raises(ValueError):
        parse_verdict(reply)


def test_closing_exclamation_marks_raises() -> None:
    """Replacing the closing three backticks with !!! raises ValueError."""
    reply = f"```{_VALID_OBJ}!!!"
    with pytest.raises(ValueError):
        parse_verdict(reply)
