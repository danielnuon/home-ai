"""Reject contradictory commit identities in the merge quality check."""

import json
import sys
from pathlib import Path

sys.path.insert(0, "scripts/local-coder")
import importlib

integrator = importlib.import_module("integrator")

SHA1 = "1" * 40
SHA2 = "2" * 40


def _write_jsonl(tmp_path: Path, rows: list[dict]) -> Path:
    """Write rows as JSONL and return the path."""
    path = tmp_path / "seeded-reviews.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return path


def _make_row(sha: str, day: str = "2026-12-27", caught: bool = True) -> dict:
    """Build a valid result row."""
    return {
        "version": 1,
        "day": day,
        "seed": "a",
        "model": "local",
        "verdict": "changes",
        "caught": caught,
        "sha": sha,
        "time": None,
    }


def test_conflicting_hashes_order1(tmp_path: Path) -> None:
    """Two True rows with different hashes must yield []."""
    rows = [_make_row(SHA1), _make_row(SHA2)]
    path = _write_jsonl(tmp_path, rows)
    assert integrator._seeded(path) == []


def test_conflicting_hashes_order2(tmp_path: Path) -> None:
    """Two True rows with different hashes must yield [] in reverse order."""
    rows = [_make_row(SHA2), _make_row(SHA1)]
    path = _write_jsonl(tmp_path, rows)
    assert integrator._seeded(path) == []


def test_same_hash_repeated(tmp_path: Path) -> None:
    """Same hash repeated yields [True]."""
    rows = [_make_row(SHA1), _make_row(SHA1)]
    path = _write_jsonl(tmp_path, rows)
    assert integrator._seeded(path) == [True]


def test_different_day_different_hashes(tmp_path: Path) -> None:
    """Different day with different hashes are fine."""
    rows = [_make_row(SHA1, day="2026-12-27"), _make_row(SHA2, day="2026-12-28")]
    path = _write_jsonl(tmp_path, rows)
    assert integrator._seeded(path) == [True, True]


def test_invalid_caught_int(tmp_path: Path) -> None:
    """Invalid bool caught=1 by itself must return []."""
    row = _make_row(SHA1, caught=1)
    path = _write_jsonl(tmp_path, [row])
    assert integrator._seeded(path) == []
