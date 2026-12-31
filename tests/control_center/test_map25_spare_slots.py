"""Tests for build_tasks spare slots beyond the latest 600 displayed jobs."""

from datetime import timedelta

from control_center.backends.local_queue import parse_export
from tests.control_center.test_build_totals_export import NOW, _counts, _export, _task


def _make_tasks(
    count: int,
    state: str,
    prefix: str = "t",
) -> list[dict]:
    """Return `count` tasks all in the given state."""
    return [_task(f"{prefix}{i}", state) for i in range(count)]


def test_599_review_plus_1_done_with_2_unshown_done() -> None:
    """599 review + 1 done visible, counts review=599 done=3, 2 unshown done jobs."""
    review_tasks = _make_tasks(599, "review", prefix="r")
    done_task = [_task("d0", "done")]
    visible_tasks = review_tasks + done_task
    counts = _counts(review=599, done=3)
    export = _export(
        tasks=visible_tasks,
        counts=counts,
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    # 2 unshown done ids + 1 visible review id in build_tasks
    build_tasks = {f"done{599 + i}": "done" for i in range(2)}
    # Add a visible review task that matches one of the shown tasks
    build_tasks[review_tasks[0]["id"]] = "review"
    export["build_tasks"] = build_tasks
    view = parse_export(export, NOW)
    assert view.available
    assert view.build_tasks is not None
    assert len(view.build_tasks) == 3
    assert view.build_tasks[f"done{599}"] == "done"
    assert view.build_tasks[f"done{600}"] == "done"
    assert view.build_tasks[review_tasks[0]["id"]] == "review"


def test_3rd_unshown_done_exhausts_and_rejects_build_tasks() -> None:
    """A third unshown done exhausts the spare slot and rejects build_tasks."""
    review_tasks = _make_tasks(599, "review", prefix="r")
    done_task = [_task("d0", "done")]
    visible_tasks = review_tasks + done_task
    counts = _counts(review=599, done=3)
    export = _export(
        tasks=visible_tasks,
        counts=counts,
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    # 3 unshown done ids but only 2 spare done slots
    build_tasks = {f"done{599 + i}": "done" for i in range(3)}
    build_tasks[review_tasks[0]["id"]] = "review"
    export["build_tasks"] = build_tasks
    view = parse_export(export, NOW)
    assert view.available
    assert view.build_tasks is None


def test_unknown_review_id_does_not_borrow_done_slot() -> None:
    """An unknown review id must not borrow a done slot when review is exhausted."""
    # 600 review tasks visible, review count = 600 (no spare review slots)
    review_tasks = _make_tasks(600, "review", prefix="r")
    counts = _counts(review=600)
    export = _export(
        tasks=review_tasks,
        counts=counts,
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    # Unknown review id (not in visible) + done id (spare done slot exists)
    build_tasks = {
        "unknownrev": "review",  # no spare review slots
        "done0": "done",  # spare done slot exists
    }
    export["build_tasks"] = build_tasks
    view = parse_export(export, NOW)
    assert view.available
    assert view.build_tasks is None


def test_malformed_ids_reject_evidence_map() -> None:
    """Malformed ids must still reject the whole evidence map."""
    review_tasks = _make_tasks(599, "review", prefix="r")
    done_task = [_task("d0", "done")]
    visible_tasks = review_tasks + done_task
    counts = _counts(review=599, done=3)
    export = _export(
        tasks=visible_tasks,
        counts=counts,
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    # All malformed id patterns
    build_tasks = {
        "has space": "review",
        "-leading": "done",
        "a" * 65: "review",
        "caf\xc3\xa9": "done",
        "": "review",
        "has/slash": "done",
        "UPPER": "review",
    }
    export["build_tasks"] = build_tasks
    view = parse_export(export, NOW)
    assert view.available
    assert view.build_tasks is None


def test_valid_counts_and_tasks_survive_isolated_refusal() -> None:
    """Valid total counts and displayed tasks must survive every isolated refusal."""
    review_tasks = _make_tasks(599, "review", prefix="r")
    done_task = [_task("d0", "done")]
    visible_tasks = review_tasks + done_task
    counts = _counts(review=599, done=3)
    export = _export(
        tasks=visible_tasks,
        counts=counts,
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    # No build_tasks at all - should still work
    view = parse_export(export, NOW)
    assert view.available
    assert view.build_tasks is None
    assert view.build_counts is not None
    assert view.build_counts["review"] == 599
    assert view.build_counts["done"] == 3


def test_build_tasks_equality_to_all_three_states() -> None:
    """build_tasks must show equality for visible review, hidden done, and hidden review."""
    # 600 review visible, review=601 done=3 pending=1
    # spare review=1, done=3, pending=1
    review_tasks = _make_tasks(600, "review", prefix="r")
    counts = _counts(review=601, done=3, pending=1)
    export = _export(
        tasks=review_tasks,
        counts=counts,
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    # 1 visible review + 1 hidden done + 1 hidden pending
    build_tasks = {
        review_tasks[0]["id"]: "review",  # visible
        "done999": "done",  # hidden done
        "pend999": "pending",  # hidden pending
    }
    export["build_tasks"] = build_tasks
    view = parse_export(export, NOW)
    assert view.available
    assert view.build_tasks is not None
    assert len(view.build_tasks) == 3
    assert view.build_tasks[review_tasks[0]["id"]] == "review"
    assert view.build_tasks["done999"] == "done"
    assert view.build_tasks["pend999"] == "pending"
