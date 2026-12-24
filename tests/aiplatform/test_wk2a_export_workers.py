"""Tests that the queue's export says how many jobs run at once (wk2a)."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq


def test_no_count_before_a_supervisor_starts(tmp_path: Path) -> None:
    """A queue nobody runs reports no worker count."""
    assert "workers" not in tq.export_view(tq.Queue(tmp_path), [], {}, {})


def test_the_count_is_added_and_nothing_else_changes(tmp_path: Path) -> None:
    """With a count the export gains one key and keeps the others."""
    q = tq.Queue(tmp_path)
    before = set(tq.export_view(q, [], {}, {}))
    q.workers = 4
    view = tq.export_view(q, [], {}, {})
    assert view["workers"] == 4
    assert set(view) == before | {"workers"}


def test_supervise_records_its_count(tmp_path: Path) -> None:
    """The supervisor sets the count it was started with."""

    def runner(*args: Any) -> Any:
        pytest.fail("an empty queue runs nothing")

    q = tq.Queue(tmp_path)
    tq.supervise(q, 3, runner)
    assert q.workers == 3
