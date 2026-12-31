"""Tests for probe privacy: names and source stay out of the public review record."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr
import verdict as v

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch

PROBE_A = "def test_alpha(): pass"
PROBE_B = "def test_beta(): pass"
PROBES = [
    {"name": "test_alpha", "code": PROBE_A},
    {"name": "test_beta", "code": PROBE_B},
]


def _meta(model: str = "fake-model", sha: str = "deadbeef" * 5) -> dict:
    return {"model": model, "sha": sha, "time": "2026-01-01T00:00:00Z", "minutes": 1}


def test_read_review_keeps_two_probes_no_source() -> None:
    """read_review on valid patch retains probe count 2, model, sha, no source."""
    text = _verdict_text("approve", [], PROBES)
    p = patch(text)
    result = lr.read_review(p, _meta())
    assert result["probes"] == 2
    assert result["model"] == "fake-model"
    assert result["sha"] == "deadbeef" * 5
    assert result["verdict"] == "approve"
    assert result["error"] == ""
    rec = json.loads(json.dumps(result))
    assert "test_alpha" not in json.dumps(rec)
    assert "test_beta" not in json.dumps(rec)
    assert PROBE_A not in json.dumps(rec)
    assert PROBE_B not in json.dumps(rec)


def test_parse_verdict_keeps_names_in_order() -> None:
    """parse_verdict on verdict_text keeps both probe names in order."""
    text = _verdict_text("approve", [], PROBES)
    p = patch(text)
    vt = lr.verdict_text(p)
    parsed = v.parse_verdict(vt)
    assert len(parsed.probes) == 2
    assert parsed.probes[0].name == "test_alpha"
    assert parsed.probes[1].name == "test_beta"


def test_probe_module_emits_both_once() -> None:
    """probe_module emits both definitions, exactly once each."""
    text = _verdict_text("approve", [], PROBES)
    p = patch(text)
    vt = lr.verdict_text(p)
    parsed = v.parse_verdict(vt)
    mod = v.probe_module(parsed.probes)
    assert mod.count(PROBE_A) == 1
    assert mod.count(PROBE_B) == 1


def test_blocks_with_one_failure() -> None:
    """blocks returns True when there is one probe failure."""
    text = _verdict_text("approve", [], PROBES)
    p = patch(text)
    vt = lr.verdict_text(p)
    parsed = v.parse_verdict(vt)
    assert v.blocks(parsed, 1) is True


def test_duplicate_probe_names_rejected() -> None:
    """Duplicate probe names are rejected; error has no source code."""
    dup = [{"name": "test_alpha", "code": PROBE_A}, {"name": "test_alpha", "code": PROBE_A}]
    text = _verdict_text("approve", [], dup)
    p = patch(text)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert "duplicate" in result["error"].lower()
    assert PROBE_A not in result["error"]
