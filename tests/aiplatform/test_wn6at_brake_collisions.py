"""Tests for brake collisions: conflicting seeded reviews return []."""

import json
import sys
from pathlib import Path

# Add scripts/local-coder to sys.path relative to the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

from integrator import _seeded
from seeded_review import parse_results


def _make_line(
    caught: bool,
    *,
    day: str = "2026-12-27",
    seed: str = "a",
    model: str = "local",
    verdict: str = "changes",
) -> str:
    """One JSONL line for a seeded review record."""
    obj = {
        "version": 1,
        "day": day,
        "seed": seed,
        "model": model,
        "verdict": verdict,
        "caught": caught,
        "sha": "e" * 40,
        "time": None,
    }
    return json.dumps(obj)


def test_conflicting_order_false_true_returns_empty(tmp_path: Path) -> None:
    """[False, True] with identical (day,seed,model) yields []."""
    lines = [_make_line(False), _make_line(True)]
    lines.extend(_make_line(True, seed=f"s{i}") for i in range(30))
    path = tmp_path / "results.jsonl"
    path.write_text("\n".join(lines) + "\n")
    assert _seeded(path) == []


def test_conflicting_order_true_false_returns_empty(tmp_path: Path) -> None:
    """[True, False] with identical (day,seed,model) yields []."""
    lines = [_make_line(True), _make_line(False)]
    lines.extend(_make_line(True, seed=f"s{i}") for i in range(30))
    path = tmp_path / "results.jsonl"
    path.write_text("\n".join(lines) + "\n")
    assert _seeded(path) == []


def test_parse_results_retains_last_valid_line(tmp_path: Path) -> None:
    """parse_results on the same conflict retains the last valid line."""
    lines = [_make_line(False), _make_line(True)]
    records, problems = parse_results("\n".join(lines))
    assert len(records) == 1
    assert records[0]["caught"] is True
    assert problems == []
