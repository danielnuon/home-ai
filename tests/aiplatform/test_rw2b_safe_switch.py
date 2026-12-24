"""Tests that a mode switch never unloads a model that is generating."""

import threading

import pytest

from aiplatform.inference.arbiter import Arbiter, Mode, SwitchRefused
from aiplatform.inference.engine import MockEngine, MockModel
from aiplatform.inference.families import GB, Family
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.lock import Assignment
from aiplatform.inference.worker import Call, NotLoaded, Priority, Worker
from tests.aiplatform.inference_world import make_engine, make_lock


def _worker(engine: MockEngine) -> Worker:
    """A worker in mode L whose review model, ``coder``, is loaded only in a window."""
    lock = make_lock()
    lock.assignments[Family.CODE] = Assignment("conv")
    lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")
    arbiter = Arbiter(lock, engine)
    arbiter.start()
    return Worker(arbiter)


def _review() -> Call:
    """A review call for the window's model."""
    return Call(Family.REVIEW, "r", 100, priority=Priority.BATCH, model="coder")


class Running:
    """A call that runs in its own thread, started and streaming."""

    def __init__(self, worker: Worker, call: Call) -> None:
        """Start ``call`` and wait for its first token."""
        self.records: list[CallRecord] = []
        streaming = threading.Event()
        call.on_token = lambda _token, _attempt: streaming.set()
        self.thread = threading.Thread(target=lambda: self.records.extend(worker.run(call)))
        self.thread.start()
        assert streaming.wait(5)

    def end(self) -> CallRecord:
        """Wait for the call and return its record."""
        self.thread.join(10)
        (record,) = self.records
        return record


def _slow() -> MockEngine:
    """An engine whose review model answers for a few seconds."""
    return make_engine(0.005, coder=MockModel(int(18 * GB), answer_tokens=800))


def test_a_window_swaps_the_models_and_back() -> None:
    """In the window only the reviewer serves; afterwards only the normal model does."""
    worker = _worker(make_engine())
    worker.switch(Mode.S, Family.REVIEW)
    assert worker.arbiter.state.loaded == {"coder", "embed", "small"}
    assert worker.run(_review())[0].model == "coder"
    with pytest.raises(NotLoaded):
        worker.run(Call(Family.CODE, "c", 100, priority=Priority.BATCH))
    worker.switch(Mode.L)
    assert worker.arbiter.state.loaded == {"conv", "embed"}
    with pytest.raises(NotLoaded):
        worker.run(_review())
    assert worker.switching is False


def test_the_way_back_stops_a_running_review() -> None:
    """Going back to mode L preempts the review before its model is unloaded."""
    worker = _worker(_slow())
    worker.switch(Mode.S, Family.REVIEW)
    review = Running(worker, _review())
    worker.switch(Mode.L, wait_s=5)
    assert review.end().stop_reason == "preempted"
    assert (worker.arbiter.mode, worker.active) == (Mode.L, 0)


def test_a_paused_review_stops_too() -> None:
    """A review that pauses for Owner chat still makes way for the switch."""
    worker = _worker(_slow())
    worker.switch(Mode.S, Family.REVIEW)
    review = Running(worker, _review())
    with worker.cond:
        worker.interactive += 1
    worker.switch(Mode.L, wait_s=5)
    assert review.end().stop_reason == "preempted"


def test_a_window_does_not_interrupt_a_call() -> None:
    """A window is refused while a call runs, and the call finishes."""
    worker = _worker(make_engine(0.005, conv=MockModel(int(20 * GB), answer_tokens=100)))
    owner = Running(worker, Call(Family.CONVERSE, "o", 100))
    with pytest.raises(SwitchRefused, match="a call is running"):
        worker.switch(Mode.S, Family.REVIEW)
    assert owner.end().stop_reason == "finished"
    assert (worker.arbiter.mode, worker.switching) == (Mode.L, False)


def test_an_owner_who_waits_also_refuses_a_window() -> None:
    """A chat message that has not started yet counts as a call."""
    worker = _worker(make_engine())
    worker.interactive = 1
    with pytest.raises(SwitchRefused, match="a call is running"):
        worker.switch(Mode.S, Family.REVIEW)


def test_a_failed_load_brings_the_normal_model_back(monkeypatch: pytest.MonkeyPatch) -> None:
    """When the reviewer does not load, the worker returns to mode L and says why."""
    engine = make_engine()
    worker = _worker(engine)
    load = engine.load

    def fails(model: str, size: int) -> None:
        if model == "coder":
            raise MemoryError("made-up fault")
        load(model, size)

    monkeypatch.setattr(engine, "load", fails)
    with pytest.raises(MemoryError, match="made-up fault"):
        worker.switch(Mode.S, Family.REVIEW)
    assert (worker.arbiter.mode, engine.loaded) == (Mode.L, {"conv", "embed"})
    assert worker.switching is False


def test_a_call_that_does_not_stop_blocks_the_switch() -> None:
    """The pool is left alone when a stream does not end in time."""
    worker = _worker(make_engine())
    worker.active = 1
    with pytest.raises(SwitchRefused, match="did not stop"):
        worker.switch(Mode.L, wait_s=0.05)
    assert (worker.arbiter.history[-1][1], worker.switching) == (Mode.L, False)
    assert len(worker.arbiter.history) == 1


def test_only_one_switch_at_a_time() -> None:
    """A second switch is refused and leaves the first one's flag alone."""
    worker = _worker(make_engine())
    worker.switching = True
    with pytest.raises(SwitchRefused, match="already running"):
        worker.switch(Mode.L)
    assert worker.switching is True
