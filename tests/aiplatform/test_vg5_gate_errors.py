"""A gate whose sandbox fails is the queue's fault, and each gate's minutes are kept (vg5)."""

import importlib
import json
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_local_queue_metrics import queue_with
from tests.aiplatform.test_vg3_verify_wiring import (  # noqa: F401 (bench is a fixture)
    TASK,
    Bench,
    bench,
    gates,
    tq,
)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each reading of the clock is 90 seconds after the last one."""
    ticks = iter(range(0, 9000, 90))
    monkeypatch.setattr(tq.time, "monotonic", lambda: next(ticks))


@pytest.mark.usefixtures("clock")
@pytest.mark.parametrize(
    ("order", "want"),
    [([True, False], {"red": 1.5, "mutation": 1.5}), ([False], {"mutation": 1.5}), ([], None)],
)
def test_each_gate_records_its_minutes(
    bench: Bench,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    order: list[bool],
    want: dict[str, float] | None,
) -> None:
    """Only the gates that ran a command have a time."""

    def body(_f: Any, _p: str, _l: str, run: Any, _r: Any) -> tuple[bool, str]:
        assert [run("cmd", on_base, 5) for on_base in order] == [(1, "output")] * len(order)
        return False, "red check: nothing failed"

    gates(monkeypatch, body)
    result = {"task_dir": str(bench.dir), "base": "abc"}
    assert tq.verify(TASK, result, bench.log) == (False, "red check: nothing failed")
    assert result.get("gate_minutes") == want


@pytest.mark.usefixtures("clock")
def test_a_gate_that_stops_still_records_its_minutes(
    bench: Bench,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The time is kept when the sandbox fails, and no gate folder stays behind."""

    def stop(*_: Any) -> tuple[int, str]:
        raise tq.AttemptFailed("gate: containment refused", infra=True)

    monkeypatch.setattr(tq, "_gate_run", stop)
    gates(monkeypatch, lambda _f, _p, _l, run, _r: run("cmd", False, 5))
    result = {"task_dir": str(bench.dir), "base": "abc"}
    with pytest.raises(tq.AttemptFailed, match="containment refused"):
        tq.verify(TASK, result, bench.log)
    assert result["gate_minutes"] == {"mutation": 1.5}
    assert not (bench.dir.parent / "t1-gates").exists()


@pytest.mark.parametrize("infra", [False, True])
def test_the_queue_writes_the_minutes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, infra: bool
) -> None:
    """They reach metrics.jsonl; a sandbox failure costs no attempt and gives no advice."""
    queue = importlib.import_module("task_queue")
    q = queue_with(tmp_path, demo="---\nid: demo\n---\n# A task\n\nBody.\n")
    task = q.claim(q.load("demo"))
    task["baseline_ok"] = True
    ran = {"exit_status": "Submitted", "files_touched": ["a.py"]}

    def verify(_task: Any, result: dict[str, Any], _log: Path) -> tuple[bool, str]:
        result["gate_minutes"]["red"] = 0.4
        if infra:
            raise queue.AttemptFailed("gate: containment refused", infra=True)
        return False, "red check: nothing failed"

    monkeypatch.setattr(queue, "sh", lambda *_a, **_k: 0)
    monkeypatch.setattr(queue, "run_agent", lambda *_a, **_k: (dict(ran), ""))
    monkeypatch.setattr(queue, "verify", verify)
    outcome = queue.execute(task, "origin/main", q)
    assert outcome["infra"] is infra
    assert ("feedback" in outcome) is not infra
    q.finish(task, outcome)
    line = json.loads((q.root / "metrics.jsonl").read_text())
    assert line["gate_minutes"] == {"red": 0.4}
    assert line["result"] == ("infra" if infra else "failed")
    assert task["attempts"] == (0 if infra else 1)
