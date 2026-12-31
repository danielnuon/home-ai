"""Tests that an approved item with probes triggers the review probes callback."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_lr6a_review_run import (
    SHA,
    _agent,
    _review,
    _verdict_text,
    patch,
)


def test_approved_item_with_probes_calls_review_probes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An approved review with two probes runs each of them alone, in order."""
    q = tq.Queue(tmp_path / "q")
    q.save(
        tq.new_task("a", {"data_class": "public"}, None)
        | {"state": "review", "sha": SHA, "work_item": "request-a"},
        "review",
    )
    review = _review(q)
    probes = [
        {"name": "test_one", "code": "def test_one():\n    assert 1 == 1\n"},
        {"name": "test_two", "code": "def test_two():\n    assert 1 == 1\n"},
    ]
    verdict_text = _verdict_text("approve", [], probes)
    _agent(monkeypatch, tmp_path, patch(verdict_text))
    calls: list[tuple[str, tuple[str, ...]]] = []

    def fake_run_probes(sha: str, probes: tuple[Any, ...]) -> bool:
        calls.append((sha, tuple(p.name for p in probes)))
        return True

    monkeypatch.setattr(tq, "_run_review_probes", fake_run_probes, raising=False)
    result = tq.review_attempt(review, q, tmp_path / "log", {})
    lr = result["local_review"]
    assert q.load("a").get("review") != "approve"
    assert lr["verdict"] == "approve"
    assert lr["blocks"] is False
    assert lr["probes"] == 2
    assert calls == [(SHA, ("test_one",)), (SHA, ("test_two",))]
    assert lr["probe_result"] == {"sha": SHA, "count": 2, "passed": True}


def test_empty_probes_list_does_not_call_review_probes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A review with no probes does not call _run_review_probes."""
    q = tq.Queue(tmp_path / "q")
    q.save(
        tq.new_task("a", {"data_class": "public"}, None)
        | {"state": "review", "sha": SHA, "work_item": "request-a"},
        "review",
    )
    review = _review(q)
    verdict_text = _verdict_text("approve", [], [])
    _agent(monkeypatch, tmp_path, patch(verdict_text))
    calls: list[tuple[str, tuple[str, ...]]] = []

    def fake_run_probes(sha: str, probes: tuple[Any, ...]) -> bool:
        calls.append((sha, tuple(p.name for p in probes)))
        return True

    monkeypatch.setattr(tq, "_run_review_probes", fake_run_probes, raising=False)
    result = tq.review_attempt(review, q, tmp_path / "log", {})
    assert calls == []
    assert "probe_result" not in result["local_review"]
