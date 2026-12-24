"""Tests that the Owner's message ends a review window."""

import threading

import pytest

from aiplatform.inference.arbiter import Arbiter, Mode, SwitchRefused
from aiplatform.inference.engine import MockEngine, MockModel
from aiplatform.inference.families import GB, Family
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.lock import Assignment
from aiplatform.inference.worker import Call, Priority, Worker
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


def _window() -> Worker:
    """A worker in a review window, with a review model that answers for a few seconds."""
    worker = _worker(make_engine(0.005, coder=MockModel(int(18 * GB), answer_tokens=800)))
    worker.switch(Mode.S, Family.REVIEW)
    return worker


def test_the_owner_gets_the_normal_model_back() -> None:
    """An Owner call stops the review, and the Owner's usual model answers."""
    worker = _window()
    review = Running(worker, _review())
    (owner,) = worker.run(Call(Family.CONVERSE, "o", 100))
    assert (owner.model, owner.stop_reason) == ("conv", "finished")
    assert review.end().stop_reason == "preempted"
    assert (worker.arbiter.mode, worker.active, worker.interactive) == (Mode.L, 0, 0)


def test_two_messages_at_once() -> None:
    """Only one of them switches; both get the normal model."""
    worker = _window()
    start = threading.Barrier(2)
    records: list[CallRecord] = []

    def ask() -> None:
        start.wait(5)
        records.extend(worker.run(Call(Family.CONVERSE, "o", 100)))

    threads = [threading.Thread(target=ask) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert [r.model for r in records] == ["conv", "conv"]
    assert [new for _old, new in worker.arbiter.history] == [Mode.L, Mode.S, Mode.L]


def test_a_message_while_the_window_opens() -> None:
    """The message waits for the switch that is running and then ends the window."""
    worker = _window()
    with worker.cond:
        worker.switching = True
    records: list[CallRecord] = []
    call = Call(Family.CONVERSE, "o", 100)
    thread = threading.Thread(target=lambda: records.extend(worker.run(call)))
    thread.start()
    thread.join(0.2)
    assert thread.is_alive()
    with worker.cond:
        worker.switching = False
        worker.cond.notify_all()
    thread.join(10)
    assert [r.model for r in records] == ["conv"]


def test_a_refused_switch_still_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    """When the window cannot be ended, the small model answers."""
    worker = _window()

    def refuse(*_args: object) -> None:
        raise SwitchRefused("made-up reason")

    monkeypatch.setattr(worker, "switch", refuse)
    assert worker.run(Call(Family.CONVERSE, "o", 100))[0].model == "small"


@pytest.mark.parametrize("mode", [Mode.L, Mode.F])
def test_other_modes_are_left_alone(monkeypatch: pytest.MonkeyPatch, mode: Mode) -> None:
    """Outside a window an Owner call never switches."""
    worker = _worker(make_engine())
    worker.arbiter.enter(mode)
    monkeypatch.setattr(worker, "switch", lambda *_a: pytest.fail("the mode was switched"))
    assert worker.run(Call(Family.CONVERSE, "o", 100))[0].stop_reason == "finished"
    assert worker.arbiter.mode is mode
