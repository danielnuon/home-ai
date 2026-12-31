"""Tests that a failed probe turns an approve verdict into a blocking finding."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq
from verdict import Probe

from tests.aiplatform.test_lr2_read_review import _verdict_text
from tests.aiplatform.test_lr6a_review_run import SHA, _agent, _review, patch

PRIVATE_MARKER = "do-not-publish-source"


def _make_verdict_with_probe(verdict: str, probes: list[dict[str, Any]]) -> str:
    """Return a verdict text with the given probes list."""
    return _verdict_text(verdict, [], probes)


def test_failed_probe_blocks_approval(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A failing probe makes an approve verdict block with one probe_result."""
    q = tq.Queue(tmp_path / "q")
    q.save(
        tq.new_task("a", {"data_class": "public"}, None)
        | {"state": "review", "sha": SHA, "work_item": "request-a"},
        "review",
    )
    probe_code = "def test_marker():\n    assert False\n    # " + PRIVATE_MARKER
    probes_data = [{"name": "test_marker", "code": probe_code}]
    verdict_text = _make_verdict_with_probe("approve", probes_data)
    _agent(monkeypatch, tmp_path, patch(verdict_text))
    calls = []

    def fake_run_probes(sha: str, probes_list: tuple[Probe, ...]) -> bool:
        calls.append((sha, probes_list))
        return False

    monkeypatch.setattr(tq, "_run_review_probes", fake_run_probes, raising=False)
    review = _review(q)
    result = tq.review_attempt(review, q, tmp_path / "log", {})
    local = result["local_review"]
    assert local["blocks"] is True
    assert local["probes"] == 1
    assert local["probe_result"] == {"sha": SHA, "count": 1, "passed": False}
    assert len(local["findings"]) >= 1
    assert any(f["severity"] == "blocking" for f in local["findings"])
    assert local["verdict"] == "changes"
    dumped = json.dumps(result)
    assert PRIVATE_MARKER not in dumped
    assert len(calls) == 1


def test_oserror_probe_blocks_and_hides_marker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An OSError from the probe callback hides the private marker entirely."""
    q = tq.Queue(tmp_path / "q")
    q.save(
        tq.new_task("a", {"data_class": "public"}, None)
        | {"state": "review", "sha": SHA, "work_item": "request-a"},
        "review",
    )
    probe_code = "def test_marker():\n    assert False\n    # " + PRIVATE_MARKER
    probes_data = [{"name": "test_marker", "code": probe_code}]
    verdict_text = _make_verdict_with_probe("approve", probes_data)
    _agent(monkeypatch, tmp_path, patch(verdict_text))

    def fake_fail(sha: str, probes_list: tuple[Probe, ...]) -> bool:
        raise OSError("private: " + PRIVATE_MARKER)

    monkeypatch.setattr(tq, "_run_review_probes", fake_fail, raising=False)
    review = _review(q)
    with pytest.raises(tq.AttemptFailed) as exc:
        tq.review_attempt(review, q, tmp_path / "log", {})
    assert PRIVATE_MARKER not in str(exc.value)
