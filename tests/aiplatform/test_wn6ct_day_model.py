"""Test integrator._seeded with day-model identity and window selection."""

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import integrator
import seeded_review

BASE = date(2026, 12, 1)
SEEDS = ("a", "b", "c")
SHA = "e" * 40


def _rec(day, seed, caught, model="local"):
    return json.dumps(
        {
            "version": 1,
            "day": day,
            "seed": seed,
            "model": model,
            "verdict": "changes",
            "caught": caught,
            "sha": SHA,
            "time": None,
        }
    )


def _write(tmp, entries):
    p = tmp / "r.jsonl"
    p.write_text("\n".join(entries) + "\n")
    return p


def test_33_unique_days_reverse_window(tmp_path):
    """33 unique day+seed combos over 11 days, reverse order, window of 30."""
    entries = []
    for offset in range(10, -1, -1):
        d = (BASE + timedelta(days=offset)).isoformat()
        for s in SEEDS:
            if offset == 0:
                entries.append(_rec(d, s, False))
            else:
                entries.append(_rec(d, s, True))
    earliest = BASE.isoformat()
    for s in SEEDS:
        entries.append(_rec(earliest, s, False))
    entries.append(_rec(earliest, "a", False, model="old"))
    result = integrator._seeded(_write(tmp_path, entries))
    assert len(result) == 30
    assert result == [True] * 30
    assert seeded_review.RECORD_VERSION == 1


def test_bad_line_empty_history(tmp_path):
    """A bad line anywhere must give an empty history."""
    entries = [
        _rec(BASE.isoformat(), "a", True),
        "not json",
        _rec((BASE + timedelta(days=1)).isoformat(), "b", True),
    ]
    result = integrator._seeded(_write(tmp_path, entries))
    assert result == []


def test_absent_file_empty(tmp_path):
    """Absent file gives [] from _seeded."""
    assert integrator._seeded(tmp_path / "missing.jsonl") == []


def test_symlink_file_empty(tmp_path):
    """Symlink file gives [] from _seeded (read_file does not follow links)."""
    target = tmp_path / "target.jsonl"
    target.write_text(_rec(BASE.isoformat(), "a", True))
    link = tmp_path / "link.jsonl"
    os.symlink(target, link)
    assert integrator._seeded(link) == []
