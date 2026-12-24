"""Tests for decode time and batch size metrics fields."""

import json
from pathlib import Path

from tests.aiplatform.test_local_queue_metrics import queue_with


def test_usage_with_prefill_decode_max_streams(tmp_path: Path) -> None:
    """Test that prefill_ms, decode_ms, max_streams are written when present."""
    q = queue_with(tmp_path)
    outcome = {
        "model": "qwen-1",
        "ok": True,
        "usage": {
            "calls": 2,
            "tokens_in": 10,
            "cached_tokens": 4,
            "tokens_out": 7,
            "prefill_ms": 120,
            "decode_ms": 1000,
            "max_streams": 4,
        },
    }
    q._write_metrics({"id": "demo"}, outcome)

    metrics_path = q.root / "metrics.jsonl"
    text = metrics_path.read_text()
    lines = [json.loads(line) for line in text.strip().splitlines()]
    m = lines[0]

    assert m["prefill_ms"] == 120
    assert m["decode_ms"] == 1000
    assert m["max_streams"] == 4


def test_usage_without_prefill_decode_max_streams(tmp_path: Path) -> None:
    """Test that prefill_ms, decode_ms, max_streams are None when missing."""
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
    }
    q._write_metrics({"id": "demo"}, outcome)

    metrics_path = q.root / "metrics.jsonl"
    text = metrics_path.read_text()
    lines = [json.loads(line) for line in text.strip().splitlines()]
    m = lines[0]

    assert m["prefill_ms"] is None
    assert m["decode_ms"] is None
    assert m["max_streams"] is None


def test_negative_values_write_none(tmp_path: Path) -> None:
    """Negative values for prefill_ms, decode_ms, max_streams write None."""
    q = queue_with(tmp_path)
    outcome = {
        "model": "qwen-1",
        "ok": True,
        "usage": {
            "calls": 2,
            "tokens_in": 10,
            "cached_tokens": 4,
            "tokens_out": 7,
            "prefill_ms": -1,
            "decode_ms": -100,
            "max_streams": -4,
        },
    }
    q._write_metrics({"id": "demo"}, outcome)

    metrics_path = q.root / "metrics.jsonl"
    text = metrics_path.read_text()
    lines = [json.loads(line) for line in text.strip().splitlines()]
    m = lines[0]

    assert m["prefill_ms"] is None
    assert m["decode_ms"] is None
    assert m["max_streams"] is None


def test_float_values_write_none(tmp_path: Path) -> None:
    """Float values for prefill_ms, decode_ms, max_streams write None."""
    q = queue_with(tmp_path)
    outcome = {
        "model": "qwen-1",
        "ok": True,
        "usage": {
            "calls": 2,
            "tokens_in": 10,
            "cached_tokens": 4,
            "tokens_out": 7,
            "prefill_ms": 1.5,
            "decode_ms": 1000.0,
            "max_streams": 4.0,
        },
    }
    q._write_metrics({"id": "demo"}, outcome)

    metrics_path = q.root / "metrics.jsonl"
    text = metrics_path.read_text()
    lines = [json.loads(line) for line in text.strip().splitlines()]
    m = lines[0]

    assert m["prefill_ms"] is None
    assert m["decode_ms"] is None
    assert m["max_streams"] is None


def test_bool_values_write_none(tmp_path: Path) -> None:
    """Bool values for prefill_ms, decode_ms, max_streams write None."""
    q = queue_with(tmp_path)
    outcome = {
        "model": "qwen-1",
        "ok": True,
        "usage": {
            "calls": 2,
            "tokens_in": 10,
            "cached_tokens": 4,
            "tokens_out": 7,
            "prefill_ms": True,
            "decode_ms": False,
            "max_streams": True,
        },
    }
    q._write_metrics({"id": "demo"}, outcome)

    metrics_path = q.root / "metrics.jsonl"
    text = metrics_path.read_text()
    lines = [json.loads(line) for line in text.strip().splitlines()]
    m = lines[0]

    assert m["prefill_ms"] is None
    assert m["decode_ms"] is None
    assert m["max_streams"] is None


def test_string_values_write_none(tmp_path: Path) -> None:
    """String values for prefill_ms, decode_ms, max_streams write None."""
    q = queue_with(tmp_path)
    outcome = {
        "model": "qwen-1",
        "ok": True,
        "usage": {
            "calls": 2,
            "tokens_in": 10,
            "cached_tokens": 4,
            "tokens_out": 7,
            "prefill_ms": "120",
            "decode_ms": "1000",
            "max_streams": "4",
        },
    }
    q._write_metrics({"id": "demo"}, outcome)

    metrics_path = q.root / "metrics.jsonl"
    text = metrics_path.read_text()
    lines = [json.loads(line) for line in text.strip().splitlines()]
    m = lines[0]

    assert m["prefill_ms"] is None
    assert m["decode_ms"] is None
    assert m["max_streams"] is None
