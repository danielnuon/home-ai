"""Tests for refusing private and ambiguously displayed state markers."""

from pathlib import Path
from typing import Any

import pytest

from control_center.backends.local_queue import FileLocalQueue, parse_export
from tests.control_center.test_build_totals_export import (
    NOW,
    _counts,
    _task,
)


def _build_task_extra(
    work_step: str | None = None,
    was_private: bool | None = None,
    data_class: str | None = None,
    job: str | None = None,
) -> dict[str, Any]:
    """Build extra kwargs for a task with one or more contradictory markers."""
    extra: dict[str, Any] = {}
    if work_step is not None:
        extra["work_step"] = work_step
    if was_private is not None:
        extra["was_private"] = was_private
    if data_class is not None:
        extra["data_class"] = data_class
    if job is not None:
        extra["job"] = job
    return extra


def _export_with_build_tasks(
    tasks: list[dict[str, Any]],
    counts: dict[str, int] | None = None,
    updated: str | None = None,
    build_tasks: dict[str, str] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Return an export dict with an optional build_tasks field."""
    base: dict[str, Any] = {
        "version": 1,
        "tasks": tasks,
        "events": [],
        "reviews": [],
    }
    if counts is not None:
        base["counts"] = counts
    if updated is not None:
        base["updated"] = updated
    if build_tasks is not None:
        base["build_tasks"] = build_tasks
    return base | extra


@pytest.mark.parametrize(
    "extra_kwargs",
    [
        {"work_step": "plan"},
        {"was_private": True},
        {"data_class": "restricted"},
        {"data_class": "internal"},
        {"job": "review"},
        {"job": "draft"},
        {"job": "unknown"},
    ],
)
def test_invalid_visible_markers_refuse_build_tasks(
    extra_kwargs: dict[str, Any],
) -> None:
    """A task with contradictory markers must not supply build_tasks."""
    task = _task("alpha", "done", **extra_kwargs)
    export = _export_with_build_tasks(
        tasks=[task],
        counts=_counts(done=1),
        updated=NOW.isoformat(),
        build_tasks={"alpha": "done"},
    )
    view = parse_export(export, NOW)
    assert view.available
    assert view.build_counts is not None
    assert view.build_tasks is None


def test_nul_byte_in_task_id_refuses_build_tasks() -> None:
    """A task id with an embedded NUL byte must not supply build_tasks."""
    task = _task("alpha\x00beta", "done")
    export = _export_with_build_tasks(
        tasks=[task],
        counts=_counts(done=1),
        updated=NOW.isoformat(),
        build_tasks={"alpha\x00beta": "done"},
    )
    view = parse_export(export, NOW)
    assert view.available
    assert view.build_counts is not None
    assert view.build_tasks is None


def test_duplicate_json_key_in_build_tasks() -> None:
    """Duplicate raw JSON keys inside build_tasks must not supply evidence."""
    tmp_path = Path("/tmp")
    queue_file = tmp_path / "queue.json"
    raw_json = '{"version":1,"tasks":[],"events":[],"reviews":[],"counts":{"done":1},"updated":"2026-12-10T19:00:00+00:00","build_tasks":{"alpha":"done","alpha":"done"}}'
    queue_file.write_text(raw_json)
    try:
        queue = FileLocalQueue(queue_file)
        view = queue.overview()
        assert view.build_tasks is None
    finally:
        queue_file.unlink(missing_ok=True)
