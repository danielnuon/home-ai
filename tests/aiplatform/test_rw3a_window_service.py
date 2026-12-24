"""Tests that the worker opens a review window and always closes it again."""

import time
from collections.abc import Iterator

import pytest

from aiplatform.inference import service as module
from aiplatform.inference.arbiter import Arbiter, Mode, SwitchRefused
from aiplatform.inference.families import Family
from aiplatform.inference.lock import Assignment
from aiplatform.inference.service import WorkerService
from aiplatform.inference.worker import Worker
from tests.aiplatform.inference_world import make_engine, make_lock


@pytest.fixture
def service() -> Iterator[WorkerService]:
    """A service in mode L whose review model, ``coder``, is loaded only in a window."""
    lock = make_lock()
    lock.assignments[Family.CODE] = Assignment("conv")
    lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")
    arbiter = Arbiter(lock, make_engine())
    arbiter.start()
    made = WorkerService(Worker(arbiter), "t" * 40)
    yield made
    if made.window_timer is not None:
        made.window_timer.cancel()


def _mode(service: WorkerService) -> Mode:
    """The pool's mode."""
    return service.worker.arbiter.mode


def _wait_for_l(service: WorkerService) -> bool:
    """Whether the pool is back in mode L within five seconds."""
    end = time.monotonic() + 5
    while _mode(service) is not Mode.L and time.monotonic() < end:
        time.sleep(0.01)
    return _mode(service) is Mode.L


def test_open_and_close(service: WorkerService) -> None:
    """A window opens once, and closing twice is no error."""
    service.open_window(5)
    assert _mode(service) is Mode.S
    assert "coder" in service.worker.arbiter.state.loaded
    timer = service.window_timer
    assert timer is not None
    assert (timer.interval, timer.daemon) == (300, True)
    with pytest.raises(SwitchRefused, match="only from mode L"):
        service.open_window(5)
    service.close_window()
    assert _mode(service) is Mode.L
    service.close_window()
    assert len(service.worker.arbiter.history) == 3


@pytest.mark.parametrize("minutes", [0, -1, 361, True, "5", 5.0, None])
def test_bad_minutes_open_nothing(service: WorkerService, minutes: object) -> None:
    """Only a whole number from 1 to 360 opens a window."""
    with pytest.raises(ValueError, match="minutes"):
        service.open_window(minutes)
    assert _mode(service) is Mode.L
    assert service.window_timer is None


@pytest.mark.parametrize("minutes", [1, 360])
def test_both_ends_of_the_range_are_fine(service: WorkerService, minutes: int) -> None:
    """The shortest and the longest window open."""
    service.open_window(minutes)
    assert _mode(service) is Mode.S


def test_the_deadline_closes_the_window(service: WorkerService) -> None:
    """Without any request the window closes by itself."""
    service.open_window(5)
    service._arm(0.05)
    assert _wait_for_l(service)


def test_a_failed_close_is_tried_again(
    service: WorkerService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The error reaches the caller, and the timer closes the window a little later."""
    monkeypatch.setattr(module, "RETRY_CLOSE_S", 0.05)
    service.open_window(5)
    switch, failed = service.worker.switch, []

    def once(mode: Mode) -> None:
        if not failed:
            failed.append(mode)
            raise SwitchRefused("made-up reason")
        switch(mode)

    monkeypatch.setattr(service.worker, "switch", once)
    with pytest.raises(SwitchRefused, match="made-up reason"):
        service.close_window()
    assert _wait_for_l(service)


def test_a_new_deadline_replaces_the_old_one(service: WorkerService) -> None:
    """Only the newest timer runs."""
    service._arm(60)
    first = service.window_timer
    service._arm(60)
    assert first is not None
    assert first.finished.is_set()
    assert service.window_timer is not first
