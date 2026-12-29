"""Tests for build_tasks field on LocalQueueOverview in parse_export."""

from datetime import timedelta

from control_center.backends.local_queue import parse_export
from tests.control_center.test_build_totals_export import (
    NOW,
    _counts,
    _export,
    _task,
)


def test_build_tasks_present_for_valid_report() -> None:
    """A valid report with one done and one review task exposes build_tasks."""
    done_task = _task("t-done", "done")
    review_task = _task("t-review", "review")
    export = _export(
        tasks=[done_task, review_task],
        counts=_counts(done=1, review=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t-done": "done", "t-review": "review"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is not None
    assert view.build_tasks["t-done"] == "done"
    assert view.build_tasks["t-review"] == "review"


def test_build_tasks_none_for_stale_report() -> None:
    """A stale report does not carry build_tasks."""
    task = _task("t1", "done")
    export = _export(
        tasks=[task],
        counts=_counts(done=1),
        updated=(NOW - timedelta(hours=3)).isoformat(),
        build_tasks={"t1": "done"},
    )
    view = parse_export(export, NOW)
    assert view.stale
    assert view.build_tasks is None


def test_build_tasks_none_when_no_counts() -> None:
    """A report without counts field has no build_tasks."""
    task = _task("t1", "running")
    export = _export(
        tasks=[task],
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t1": "running"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_build_tasks_excluded_from_model_dump() -> None:
    """build_tasks must not appear in model_dump output."""
    done_task = _task("t-done", "done")
    review_task = _task("t-review", "review")
    export = _export(
        tasks=[done_task, review_task],
        counts=_counts(done=1, review=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t-done": "done", "t-review": "review"},
    )
    view = parse_export(export, NOW)
    dump = view.model_dump()
    assert "build_tasks" not in dump


def test_build_tasks_excluded_from_model_dump_json() -> None:
    """build_tasks must not appear in model_dump_json output."""
    done_task = _task("t-done", "done")
    review_task = _task("t-review", "review")
    export = _export(
        tasks=[done_task, review_task],
        counts=_counts(done=1, review=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t-done": "done", "t-review": "review"},
    )
    view = parse_export(export, NOW)
    json_str = view.model_dump_json()
    assert "build_tasks" not in json_str


def test_build_tasks_contradictory_visible_state() -> None:
    """Contradictory visible state makes build_tasks None."""
    task = _task("t1", "running")
    export = _export(
        tasks=[task],
        counts=_counts(running=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t1": "done"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_build_tasks_invalid_key_path_separator() -> None:
    """Invalid keys with path separators make build_tasks None."""
    task = _task("t1", "running")
    export = _export(
        tasks=[task],
        counts=_counts(running=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"bad/key": "running"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_build_tasks_65_char_id() -> None:
    """A 65-character task id makes build_tasks None."""
    long_id = "a" * 65
    task = _task(long_id, "done")
    export = _export(
        tasks=[task],
        counts=_counts(done=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={long_id: "done"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_build_tasks_invalid_state_value() -> None:
    """Values not one of done/review/pending/blocked/running make build_tasks None."""
    task = _task("t1", "done")
    export = _export(
        tasks=[task],
        counts=_counts(done=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t1": "invalid_state"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_build_tasks_nonmap_counts() -> None:
    """Non-mapping counts make build_tasks None."""
    task = _task("t1", "done")
    export = _export(
        tasks=[task],
        counts=_counts(done=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks="not a map",
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_build_tasks_done_beyond_reported_all() -> None:
    """Claimed done count beyond reported all makes build_tasks None."""
    task = _task("t1", "done")
    export = _export(
        tasks=[task],
        counts=_counts(done=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t1": "done", "t2": "done"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_build_tasks_stale_no_build_tasks() -> None:
    """Stale report never supplies build_tasks."""
    tasks = [_task(f"t{i}", "done") for i in range(3)]
    export = _export(
        tasks=tasks,
        counts=_counts(done=3),
        updated=(NOW - timedelta(hours=3)).isoformat(),
        build_tasks={"t0": "done", "t1": "done", "t2": "done"},
    )
    view = parse_export(export, NOW)
    assert view.stale
    assert view.build_tasks is None


def test_build_tasks_malformed_build_counts() -> None:
    """Malformed build_counts never supply build_tasks."""
    task = _task("t1", "running")
    export = _export(
        tasks=[task],
        counts={"running": -1},
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t1": "running"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_build_tasks_bad_only_drops_optional() -> None:
    """Bad build_tasks only drops the optional evidence, preserves ordinary visible rows."""
    task = _task("t1", "done")
    export = _export(
        tasks=[task],
        counts={"running": "bad"},
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"t1": "done"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None
    assert len(view.tasks) == 1
    assert view.tasks[0].id == "t1"


def test_build_tasks_hidden_older_evidence() -> None:
    """600 visible review and 5 done only in totals forms valid build_tasks."""
    review_tasks = [_task(f"t{i}", "review") for i in range(600)]
    export = _export(
        tasks=review_tasks,
        counts=_counts(review=600, done=5),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"older": "done"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks == {"older": "done"}


def test_build_tasks_older_done_accepted() -> None:
    """One older done marker must be accepted even with no done in 600 visible rows."""
    review_tasks = [_task(f"t{i}", "review") for i in range(600)]
    export = _export(
        tasks=review_tasks,
        counts=_counts(review=600, done=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
        build_tasks={"older": "done"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks == {"older": "done"}


def test_build_tasks_no_keyword_is_none() -> None:
    """Valid counts without build_tasks keyword leaves build_tasks None."""
    done_task = _task("t1", "done")
    export = _export(
        tasks=[done_task],
        counts=_counts(done=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None
