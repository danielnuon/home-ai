"""Tests for image_window: stop_reason and reader (spec 8.2, 8.3 mode I)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from aiplatform.inference.arbiter import ArbiterSettings
from aiplatform.inference.image_jobs import (
    ImageQueue,
    ImageRequest,
    ImageSession,
    MockImageEngine,
    parse_request,
)
from aiplatform.inference.image_window import (
    FACTS_MAX_AGE_S,
    MIN_FREE_GB,
    Facts,
    reader,
    stop_reason,
)
from tests.aiplatform.inference_world import make_arbiter

ARGS = {"prompt": "a lighthouse at dusk", "workspace": "personal", "data_class": "internal"}


def _facts(**changes: Any) -> Facts:
    """A Facts snapshot with defaults, overridden by changes."""
    defaults: dict[str, Any] = {
        "measured_at": 1000.0,
        "owner_waiting": False,
        "coding": False,
        "pressure": "normal",
        "free_gb": 100.0,
        "end_requested": False,
    }
    defaults.update(changes)
    return Facts(**defaults)


# ── stop_reason: one case per reason ──────────────────────────────────────


def test_end_requested() -> None:
    """End_requested returns the first reason."""
    assert stop_reason(_facts(end_requested=True), 1000.0) == "Image mode was ended."


def test_facts_too_old() -> None:
    """Facts older than FACTS_MAX_AGE_S return unknown."""
    now = 1000.0 + FACTS_MAX_AGE_S + 0.001
    assert stop_reason(_facts(measured_at=1000.0), now) == "The Mac's state isn't known."


def test_facts_from_future() -> None:
    """Facts measured_at in the future return unknown."""
    assert stop_reason(_facts(measured_at=2000.0), 1000.0) == "The Mac's state isn't known."


def test_facts_non_finite_free_gb() -> None:
    """Non-finite free_gb returns unknown."""
    assert stop_reason(_facts(free_gb=float("nan")), 1000.0) == "The Mac's state isn't known."
    assert stop_reason(_facts(free_gb=float("inf")), 1000.0) == "The Mac's state isn't known."


def test_facts_non_finite_measured_at() -> None:
    """Non-finite measured_at returns unknown."""
    assert stop_reason(_facts(measured_at=float("nan")), 1000.0) == "The Mac's state isn't known."


def test_owner_waiting() -> None:
    """Owner_waiting returns the reason."""
    assert stop_reason(_facts(owner_waiting=True), 1000.0) == "The Owner's chat comes first."


def test_coding() -> None:
    """Coding returns the reason."""
    assert stop_reason(_facts(coding=True), 1000.0) == "A coding job is running."


def test_pressure_critical() -> None:
    """Pressure 'critical' returns memory short."""
    assert stop_reason(_facts(pressure="critical"), 1000.0) == "Memory is short."


def test_pressure_empty() -> None:
    """Pressure '' returns memory short."""
    assert stop_reason(_facts(pressure=""), 1000.0) == "Memory is short."


def test_pressure_normal_cap() -> None:
    """Pressure 'Normal' (capital N) returns memory short."""
    assert stop_reason(_facts(pressure="Normal"), 1000.0) == "Memory is short."


def test_free_gb_under_min() -> None:
    """Free_gb under MIN_FREE_GB returns nearly full."""
    assert stop_reason(_facts(free_gb=49.9), 1000.0) == "The media drive is nearly full."


def test_good_normal() -> None:
    """Good facts with pressure 'normal' return None."""
    assert stop_reason(_facts(pressure="normal", free_gb=100.0), 1000.0) is None


def test_good_warning() -> None:
    """Good facts with pressure 'warning' return None."""
    assert stop_reason(_facts(pressure="warning", free_gb=100.0), 1000.0) is None


# ── Edges: exactly 60s old and exactly 50 GB are fine ─────────────────────


def test_exactly_60_seconds_old_is_fine() -> None:
    """Facts exactly FACTS_MAX_AGE_S old are still valid."""
    assert stop_reason(_facts(measured_at=1000.0), 1000.0 + FACTS_MAX_AGE_S) is None


def test_exactly_50_gb_is_fine() -> None:
    """Free_gb exactly MIN_FREE_GB is still valid."""
    assert stop_reason(_facts(free_gb=MIN_FREE_GB), 1000.0) is None


# ── Order: when everything applies, the first wins ────────────────────────


def test_order_all_apply() -> None:
    """When all reasons apply, the first one wins."""
    facts = _facts(
        end_requested=True,
        owner_waiting=True,
        coding=True,
        pressure="critical",
        free_gb=0.0,
    )
    assert stop_reason(facts, 1000.0) == "Image mode was ended."


def test_order_remove_end_requested() -> None:
    """Remove end_requested: owner_waiting wins."""
    facts = _facts(
        end_requested=False,
        owner_waiting=True,
        coding=True,
        pressure="critical",
        free_gb=0.0,
    )
    assert stop_reason(facts, 1000.0) == "The Owner's chat comes first."


def test_order_remove_owner_waiting() -> None:
    """Remove owner_waiting: coding wins."""
    facts = _facts(
        end_requested=False,
        owner_waiting=False,
        coding=True,
        pressure="critical",
        free_gb=0.0,
    )
    assert stop_reason(facts, 1000.0) == "A coding job is running."


def test_order_remove_coding() -> None:
    """Remove coding: pressure wins."""
    facts = _facts(
        end_requested=False,
        owner_waiting=False,
        coding=False,
        pressure="critical",
        free_gb=0.0,
    )
    assert stop_reason(facts, 1000.0) == "Memory is short."


def test_order_remove_pressure() -> None:
    """Remove pressure: free_gb wins."""
    facts = _facts(
        end_requested=False,
        owner_waiting=False,
        coding=False,
        pressure="normal",
        free_gb=0.0,
    )
    assert stop_reason(facts, 1000.0) == "The media drive is nearly full."


def test_order_remove_all() -> None:
    """Remove all: None."""
    facts = _facts(
        end_requested=False,
        owner_waiting=False,
        coding=False,
        pressure="normal",
        free_gb=100.0,
    )
    assert stop_reason(facts, 1000.0) is None


# ── reader: calls measure every time, OSError gives unknown ───────────────


def test_reader_calls_measure_every_time() -> None:
    """Reader calls measure on every invocation."""
    call_count = 0

    def measure() -> Facts:
        nonlocal call_count
        call_count += 1
        return _facts()

    def clock() -> float:
        return 1000.0

    fn = reader(measure, clock)
    fn()
    assert call_count == 1
    fn()
    assert call_count == 2


def test_reader_os_error_gives_unknown() -> None:
    """OSError from measure gives the unknown reason."""

    def measure() -> Facts:
        raise OSError("disk error")

    def clock() -> float:
        return 1000.0

    fn = reader(measure, clock)
    assert fn() == "The Mac's state isn't known."


def test_reader_value_error_gives_unknown() -> None:
    """ValueError from measure gives the unknown reason."""

    def measure() -> Facts:
        raise ValueError("bad data")

    def clock() -> float:
        return 1000.0

    fn = reader(measure, clock)
    assert fn() == "The Mac's state isn't known."


def test_reader_returns_stop_reason_result() -> None:
    """Reader returns whatever stop_reason returns."""

    def measure() -> Facts:
        return _facts(owner_waiting=True)

    def clock() -> float:
        return 1000.0

    fn = reader(measure, clock)
    assert fn() == "The Owner's chat comes first."


# ── Integration: ImageSession with coding starting after first of three images ──


class StatusQueue(ImageQueue):
    """The real queue with a status helper for these tests."""

    def status(self, job_id: str) -> str:
        """A job's status (test helper)."""
        return str(
            self.conn.execute("SELECT status FROM image_jobs WHERE id = ?", (job_id,)).fetchone()[0]
        )


def _setup(tmp_path: Path, **settings: Any) -> tuple[ImageSession, StatusQueue, MockImageEngine]:
    """A started arbiter in mode L, an empty queue, a mock engine and an output folder."""
    arbiter, _, _ = make_arbiter(settings=ArbiterSettings(**settings) if settings else None)
    ticks = iter(range(1, 10_000))
    queue = StatusQueue(sqlite3.connect(":memory:", isolation_level=None), lambda: next(ticks))
    engine = MockImageEngine()
    return ImageSession(arbiter, queue, engine, tmp_path), queue, engine


def _request(**changes: Any) -> ImageRequest:
    """A checked request."""
    return parse_request({**ARGS, **changes}, "aitools")


def test_coding_starts_after_first_image_leaves_two_queued(tmp_path: Path) -> None:
    """Three images queued; coding starts after the first, leaving two queued.

    stop_reason is called once in run() before entering image mode,
    then again in _drain before each job. So:
    - call 1 (run): None -> enter image mode
    - call 2 (_drain before job1): None -> job1 runs
    - call 3 (_drain before job2): coding reason -> stops
    """
    session, queue, _engine = _setup(tmp_path)
    job1 = queue.enqueue(_request())
    job2 = queue.enqueue(_request())
    job3 = queue.enqueue(_request())

    call_count = 0

    def stop_reason() -> str | None:
        nonlocal call_count
        call_count += 1
        if call_count > 2:
            return "A coding job is running."
        return None

    report = session.run(stop_reason)
    assert report.done == [job1]
    assert report.stopped == "A coding job is running."
    assert queue.status(job2) == "queued"
    assert queue.status(job3) == "queued"
