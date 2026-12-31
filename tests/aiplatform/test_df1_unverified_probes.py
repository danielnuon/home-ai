"""Tests for unverified probe evidence blocking approval."""

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_wp2_step_items import (
    APPROVES,
    ITEM,
    SHA,
    built,
    reviews,
)

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)
wi = tq.work_items


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A fresh queue with one synthetic request."""
    queue = tq.Queue(tmp_path / "q")
    folder = queue.root / wi.FOLDER / ITEM
    folder.mkdir(parents=True)
    (folder / wi.REQUEST).write_text("secret words")
    return queue


def test_missing_probe_evidence_blocks_approval(q: Any) -> None:
    """probes=2 but no probe_result means no approval."""
    built(q, local_review=APPROVES | {"probes": 2})
    (q.root / tq.DECIDE).write_text("")
    tq.step_items(q)
    assert reviews(q) == [None] * 4


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        (
            {"probes": 2, "probe_result": {"sha": SHA, "count": 2, "passed": True}},
            [None, None, None, "approve"],
        ),
        (
            {"probes": 0, "probe_result": {"sha": SHA, "count": 0, "passed": True}},
            [None] * 4,
        ),
        ({"probes": 0}, [None, None, None, "approve"]),
        ({"probes": True}, [None] * 4),
        ({"probes": -1}, [None] * 4),
        ({"probes": 11}, [None] * 4),
        ({"probes": "2"}, [None] * 4),
        ({"probes": 2, "probe_result": {"sha": "b" * 40, "count": 2, "passed": True}}, [None] * 4),
        ({"probes": 2, "probe_result": {"sha": SHA, "count": 1, "passed": True}}, [None] * 4),
        ({"probes": 2, "probe_result": {"sha": SHA, "count": 2, "passed": False}}, [None] * 4),
        ({"probes": 2, "probe_result": {"sha": SHA, "count": 2, "passed": 1}}, [None] * 4),
        ({"probes": 2, "probe_result": {"sha": SHA, "count": True, "passed": True}}, [None] * 4),
        ({"probes": 2, "probe_result": {"sha": SHA, "count": -1, "passed": True}}, [None] * 4),
        ({"probes": 2, "probe_result": {"sha": SHA, "count": "2", "passed": True}}, [None] * 4),
        ({"probes": 2, "probe_result": {"sha": SHA, "count": 11, "passed": True}}, [None] * 4),
    ],
)
def test_probe_result_variants(q: Any, extra: dict[str, Any], expected: list[Any]) -> None:
    """probe_result variations: valid sha+count+passed allow, malformed or bad values block."""
    built(q, local_review=APPROVES | extra)
    (q.root / tq.DECIDE).write_text("")
    tq.step_items(q)
    assert reviews(q) == expected
