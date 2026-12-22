"""Tests for queue metrics with invalid or missing usage/model fields."""

import json
from pathlib import Path

import pytest

from tests.aiplatform.test_local_queue_metrics import queue_with


@pytest.mark.parametrize(
    "outcome,expected",
    [
        (
            {"ok": True, "branch": "x", "note": "n"},
            {"calls": None, "tokens_in": None, "tokens_out": None, "cached_tokens": None},
        ),
        (
            {"ok": True, "branch": "x", "note": "n", "usage": "bad"},
            {"calls": None, "tokens_in": None, "tokens_out": None, "cached_tokens": None},
        ),
        (
            {
                "ok": True,
                "branch": "x",
                "note": "n",
                "usage": {
                    "calls": 0,
                    "tokens_in": True,
                    "tokens_out": 1.25,
                    "cached_tokens": -3,
                },
            },
            {"calls": 0, "tokens_in": None, "tokens_out": None, "cached_tokens": None},
        ),
    ],
)
def test_usage_counts(tmp_path: Path, outcome: dict, expected: dict) -> None:
    """Test that usage counts are None or zero as appropriate."""
    q = queue_with(tmp_path, demo="---\nid: demo\n---\n# A task\n\nBody.\n")
    q._write_metrics({"id": "demo"}, outcome)
    lines = json.loads((q.root / "metrics.jsonl").read_text())
    m = lines[0]
    for key, val in expected.items():
        assert key in m
        assert m[key] == val


@pytest.mark.parametrize(
    "model,expected_model",
    [
        (None, None),
        ("a" * 121, None),
        ("a b", None),
        (123, None),
        ("a/b.1-x_y", "a/b.1-x_y"),
    ],
)
def test_model_handling(tmp_path: Path, model, expected_model) -> None:
    """Test that model is None for invalid values and preserved for valid ones."""
    q = queue_with(tmp_path, demo="---\nid: demo\n---\n# A task\n\nBody.\n")
    q._write_metrics(
        {"id": "demo", "model": model},
        {"ok": True, "branch": "x", "note": "n"},
    )
    lines = json.loads((q.root / "metrics.jsonl").read_text())
    m = lines[0]
    assert "model" in m
    assert m["model"] == expected_model
