"""Tests for queue invalid usage and model values in metrics."""

import json
from pathlib import Path

from tests.aiplatform.test_local_queue_metrics import queue_with


def _read_metrics(q):
    """Read and parse all lines from metrics.jsonl."""
    path = q.root / "metrics.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_invalid_usage_counts(tmp_path: Path) -> None:
    """Test that invalid usage values are written as None."""
    q = queue_with(tmp_path)

    test_cases = [
        ("bad", (None, None, None, None)),
        (
            {"calls": 0, "tokens_in": True, "cached_tokens": -3, "tokens_out": 1.25},
            (0, None, None, None),
        ),
        ({"calls": 1, "tokens_in": 0, "cached_tokens": 0, "tokens_out": 5}, (1, 0, 0, 5)),
        (None, (None, None, None, None)),
    ]

    for usage, expected in test_cases:
        outcome = {"ok": True} if usage is None else {"ok": True, "usage": usage}
        q._write_metrics({"id": "demo"}, outcome)

        m = _read_metrics(q)[-1]
        assert m["calls"] == expected[0]
        assert m["tokens_in"] == expected[1]
        assert m["cached_tokens"] == expected[2]
        assert m["tokens_out"] == expected[3]


def test_invalid_model(tmp_path: Path) -> None:
    """Test that invalid model values are written as None."""
    q = queue_with(tmp_path)

    test_cases = [
        (None, None),
        ("a" * 121, None),
        ("a" * 120, "a" * 120),
        ("a b", None),
        ("", None),
        (123, None),
        ("a/b.1-x_y", "a/b.1-x_y"),
    ]

    for model, expected in test_cases:
        outcome = {"ok": True, "model": model}
        q._write_metrics({"id": "demo"}, outcome)

        m = _read_metrics(q)[-1]
        assert m["model"] == expected
