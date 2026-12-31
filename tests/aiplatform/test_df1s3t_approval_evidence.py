"""Tests for review_proof approval and probe evidence checks."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import review_proof

SHA = "a" * 40
GOOD = {
    "verdict": "approve",
    "blocks": False,
    "sha": SHA,
    "findings": [],
    "error": "",
    "probes": 0,
}


def test_good_review_is_approved():
    """Verify a good review is approved with empty or minor findings."""
    assert review_proof.approved(GOOD, SHA) is True
    review = {**GOOD, "findings": [{"severity": "minor"}]}
    assert review_proof.approved(review, SHA) is True


@pytest.mark.parametrize(
    "change",
    [
        {"error": "out of steps"},
        {"findings": [{"severity": "blocking"}]},
        {"findings": [{"severity": "minor"}, {"severity": "blocking"}]},
        {"findings": [{}]},
        {"findings": ["text"]},
        {"findings": None},
    ],
)
def test_unfinished_review_is_refused(change):
    """Each bad change makes review_proof.approved return False."""
    assert review_proof.approved({**GOOD, **change}, SHA) is False


def test_receipt_has_exactly_three_keys(tmp_path):
    """Probe result must have exactly sha, count, passed keys."""
    review = {
        **GOOD,
        "probes": 1,
        "probe_result": {"sha": SHA, "count": 1, "passed": True},
    }
    assert review_proof.probes_passed(review, SHA) is True
    with_extra_note = {**review, "probe_result": {**review["probe_result"], "note": "x"}}
    assert review_proof.probes_passed(with_extra_note, SHA) is False
    without_count = {**review, "probe_result": {**review["probe_result"]}}
    del without_count["probe_result"]["count"]
    assert review_proof.probes_passed(without_count, SHA) is False


def test_branch_with_its_own_probe_file_fails(tmp_path, monkeypatch):
    """A probe file already present causes _run_review_probes to return False."""
    import types

    import task_queue as tq
    from verdict import Probe

    monkeypatch.setitem(sys.modules, "run", types.SimpleNamespace(TASKS=tmp_path))

    def fake_checkout(source, folder, sha):
        (folder / "repo").mkdir(parents=True, exist_ok=True)
        (folder / "repo" / "_factory_probes.py").write_text("made up")

    monkeypatch.setattr(tq.probe_gate, "_checkout", fake_checkout)

    def _raise(*a, **kw):
        raise AssertionError("nothing may run")

    monkeypatch.setattr(tq, "_gate_run", _raise)
    assert tq._run_review_probes(SHA, (Probe("test_one", "def test_one(): assert True"),)) is False
