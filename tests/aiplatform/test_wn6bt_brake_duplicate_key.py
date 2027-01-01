"""Duplicate JSON keys in eligibility evidence should be rejected."""

import json
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import integrator  # noqa: E402
import seeded_review  # noqa: E402


def _make(
    version=1,
    day="2026-12-27",
    seed="a",
    model="local",
    verdict="changes",
    caught=True,
    sha="e" * 40,
    time=None,
) -> str:
    return json.dumps(
        {
            "version": version,
            "day": day,
            "seed": seed,
            "model": model,
            "verdict": verdict,
            "caught": caught,
            "sha": sha,
            "time": time,
        }
    )


def _dup_key(record: str, key: str) -> str:
    return record[:1] + f'"{key}": null, ' + record[1:]


@pytest.mark.parametrize("key", ["caught", "version", "seed", "model", "sha"])
def test_dup_key_same(tmp_path: Path, key: str) -> None:
    """A duplicate key with the same value yields []."""
    path = tmp_path / "dup.jsonl"
    path.write_text(f"{_dup_key(_make(caught=True), key)}\n{_make()}\n")
    assert integrator._seeded(path) == []


@pytest.mark.parametrize("key", ["caught", "version", "seed", "model", "sha"])
def test_dup_key_diff(tmp_path: Path, key: str) -> None:
    """A duplicate key with a different value yields []."""
    path = tmp_path / "dup.jsonl"
    bad = _make(caught=True)[:1] + f'"{key}": "x", ' + _make(caught=True)[1:]
    path.write_text(f"{bad}\n{_make()}\n")
    assert integrator._seeded(path) == []


def test_escaped_caught(tmp_path: Path) -> None:
    """An escaped equivalent spelling of caught yields []."""
    path = tmp_path / "esc.jsonl"
    bad = _make(caught=True)[:1] + '"c\\u0061ught": null, ' + _make(caught=True)[1:]
    path.write_text(f"{bad}\n{_make()}\n")
    assert integrator._seeded(path) == []


def test_valid_singleton(tmp_path: Path) -> None:
    """A valid singleton gives [True]."""
    path = tmp_path / "ok.jsonl"
    path.write_text(f"{_make(caught=True)}\n")
    assert integrator._seeded(path) == [True]


def test_seeded_review_exports() -> None:
    """seeded_review exports parse_results and brake_results."""
    assert hasattr(seeded_review, "parse_results")
    assert hasattr(seeded_review, "brake_results")
