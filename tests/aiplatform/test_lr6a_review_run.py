"""Tests that the queue runs a review and reads its verdict, and publishes nothing."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch

SHA, BASE = "a" * 40, "b" * 40
BAD = {"file": "x.py", "line": 1, "severity": "blocking", "why": "made-up fault"}


def _review(q: Any) -> dict[str, Any]:
    """The review task the queue makes for ``a``."""
    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review", "data_class": "public"}, None)
    task.update(reviews="a", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b")
    q.save(task, "queued")
    return task


def _agent(monkeypatch: pytest.MonkeyPatch, folder: Path, text: str | None) -> list[str]:
    """A made-up run that leaves this patch; returns the commits it ran on."""
    bases: list[str] = []

    def fake(_task: Any, base: str, *_rest: Any) -> tuple[dict[str, Any], str]:
        bases.append(base)
        if text is not None:
            (folder / "patch.diff").write_text(text)
        return {"task_dir": str(folder), "minutes": 3, "exit_status": "Submitted"}, ""

    monkeypatch.setattr(tq, "run_agent", fake)
    monkeypatch.setattr(tq.shim, "window_open", lambda _names: True)
    return bases


def test_a_verdict_is_read_from_the_patch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The reviewer runs on the reviewed commit, and nothing is published."""
    q = tq.Queue(tmp_path / "q")
    bases = _agent(monkeypatch, tmp_path, patch(_verdict_text("changes", [BAD], [])))
    monkeypatch.setattr(tq, "publish", lambda *_a: pytest.fail("a review was published"))
    brief: dict[str, Any] = {}
    outcome = tq.attempt(_review(q), "origin/main", q, tmp_path / "log", brief)
    assert bases == [SHA]
    assert (outcome["ok"], outcome["branch"], outcome["note"]) == (True, None, "advisory: changes")
    record = outcome["local_review"]
    assert (record["blocks"], record["sha"], record["minutes"]) == (True, SHA, 3)
    assert record["model"] == "qwen3.6-27b"
    assert (brief["minutes"], brief["exit_status"]) == (3, "Submitted")


@pytest.mark.parametrize("text", ["", "not a patch", patch("no verdict here")])
def test_no_usable_verdict_is_tried_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str
) -> None:
    """A run without a verdict fails with advice for the retry."""
    q = tq.Queue(tmp_path / "q")
    _agent(monkeypatch, tmp_path, text)
    with pytest.raises(tq.AttemptFailed, match=r"^no usable verdict: ") as failed:
        tq.review_attempt(_review(q), q, tmp_path / "log", {})
    assert "review/verdict.md" in failed.value.feedback
    assert (failed.value.infra, failed.value.final) == (False, False)


def test_a_run_that_left_nothing_is_not_the_reviewers_fault(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No result and no patch both count as trouble outside the task."""
    q = tq.Queue(tmp_path / "q")
    _agent(monkeypatch, tmp_path, None)
    with pytest.raises(tq.AttemptFailed, match="left no patch") as failed:
        tq.review_attempt(_review(q), q, tmp_path / "log", {})
    assert failed.value.infra is True
    monkeypatch.setattr(tq, "run_agent", lambda *_a: (None, "boom"))
    with pytest.raises(tq.AttemptFailed, match="boom") as failed:
        tq.review_attempt(_review(q), q, tmp_path / "log", {})
    assert failed.value.infra is True


@pytest.mark.parametrize(
    "change",
    [
        {"reviews": None},
        {"review_sha": None},
        {"review_base": None},
        {"review_model": None},
        {"data_class": "internal"},
    ],
)
def test_only_the_queues_own_reviews_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, change: dict[str, Any]
) -> None:
    """A spec dropped in the inbox cannot start a review, and a private task gets none."""
    q = tq.Queue(tmp_path / "q")
    bases = _agent(monkeypatch, tmp_path, "")
    with pytest.raises(tq.AttemptFailed) as failed:
        tq.review_attempt(_review(q) | change, q, tmp_path / "log", {})
    assert failed.value.final is True
    assert bases == []


@pytest.mark.parametrize("job", ["review", "code"])
def test_only_a_review_names_a_model_and_a_base(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, job: str
) -> None:
    """The command names both for a review only, and a review's timeline is not exported."""
    q = tq.Queue(tmp_path / "q")
    task = _review(q) | {"job": job}
    commands: list[list[str]] = []
    shared: list[str] = []

    class Proc:
        """A made-up process."""

        pid = 1

        def __init__(self, cmd: list[str], **_kw: object) -> None:
            commands.append(cmd)

    monkeypatch.setattr(tq.subprocess, "Popen", Proc)
    monkeypatch.setattr(tq, "attempt_spec", lambda *_a: tmp_path / "spec.md")
    monkeypatch.setattr(tq, "wait_exporting", lambda *_a: "{}")
    monkeypatch.setattr(tq.run_export, "export_run", lambda *_a, **_k: shared.append("a"))
    tq.run_agent(task, SHA, tmp_path / "log", q)
    extra = ["--review-model", "qwen3.6-27b", "--review-base", BASE]
    assert (commands[0][-4:] == extra) is (job == "review")
    assert ("--review-model" in commands[0]) is (job == "review")
    assert shared == ([] if job == "review" else ["a"])
