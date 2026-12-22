"""Tests for queue attempt usage metrics fields."""

import json
from pathlib import Path

from tests.aiplatform.test_local_queue_metrics import queue_with


def test_usage_fields_written_without_secrets(tmp_path: Path) -> None:
    """Test that usage fields are written to metrics.jsonl and secrets are stripped."""
    q = queue_with(tmp_path)
    outcome = {
        "model": "qwen-1",
        "ok": True,
        "usage": {
            "calls": 2,
            "tokens_in": 10,
            "cached_tokens": 4,
            "tokens_out": 7,
        },
        "secret": "FAKE_MARKER",
        "log": "FAKE_MARKER",
    }
    q._write_metrics({"id": "demo"}, outcome)

    metrics_path = q.root / "metrics.jsonl"
    text = metrics_path.read_text()

    # Assert markers are absent from the raw text
    assert "FAKE_MARKER" not in text

    # Parse JSON lines
    lines = [json.loads(line) for line in text.strip().splitlines()]
    m = lines[0]

    # Assert expected fields at top level
    assert m["lane"] == "local"
    assert m["model"] == "qwen-1"
    assert m["calls"] == 2
    assert m["tokens_in"] == 10
    assert m["cached_tokens"] == 4
    assert m["tokens_out"] == 7
